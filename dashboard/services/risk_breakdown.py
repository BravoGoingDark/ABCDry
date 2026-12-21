"""What is driving drought risk (analysis page, "What's driving risk?").

The risk itself is the published grid forecast (services/grid_risk: scenario
ensemble of SPEI, with the ridge model's driver attribution). The signals
below are NOT in that score. They are measured anomalies shown beside it,
each against the same calendar months of the WMO 1981-2010 reference:

    rain_3m      CHIRPS rain of the last 3 complete months, SPI (gamma fit)
    rain_1m      CHIRPS rain of the last complete month, SPI
    temperature  ERA5-Land mean temperature of the last month, z and degrees
    et0          FAO-56 ET0 of the last month (ERA5-Land), z and % of normal
    soil         root-zone (0-28 cm) soil water, z: the Earth Engine daily
                 layer of the map when reachable, else the grid's ERA5-Land
                 monthly value
    vegetation   MODIS NDVI of the two newest 16-day composites, z (Earth Engine)

Grid values are basin means of the 29 0.1-degree cells (GridCellClimate),
weighted by cell area. `stress` is the anomaly turned so that positive always
means "pushes toward drought".
"""
import logging

import numpy as np
from scipy import stats as scipy_stats

logger = logging.getLogger(__name__)

REF_YEARS = (1981, 2010)      # WMO reference, as the SPEI of the grid forecast
MIN_REF_YEARS = 20


def _signal(key, a, stress_sign, unit, source='', window_months=None):
    z = float(a['z'])
    out = {
        'key': key, 'in_score': False, 'unit': unit, 'source': source,
        'value': round(a['value'], 1) if a.get('value') is not None else None,
        'normal': round(a['normal'], 1) if a.get('normal') is not None else None,
        'z': round(z, 2),
        'stress': round(stress_sign * z, 2),
        'window_months': window_months,
    }
    if a.get('pct_of_normal') is not None:
        out['pct_of_normal'] = round(a['pct_of_normal'])
    if a.get('value') is not None and a.get('normal') is not None:
        out['diff'] = round(a['value'] - a['normal'], 1)
        if a['normal']:
            out['diff_pct'] = round(100 * (a['value'] - a['normal']) / a['normal'])
    return out


def _anomaly(series, months, how):
    """Current window over the last `months` months vs the same window in the
    reference years: {'value','normal','z','years'} or None."""
    if len(series) < months:
        return None
    end = series.index[-1]
    window = [end - k for k in range(months)]
    cur = series.reindex(window)
    if cur.isna().any():
        return None
    value = float(cur.sum() if how == 'sum' else cur.mean())
    past = []
    for y in range(REF_YEARS[0], REF_YEARS[1] + 1):
        shift = end.year - y
        w = series.reindex([m - 12 * shift for m in window])
        if not w.isna().any():
            past.append(float(w.sum() if how == 'sum' else w.mean()))
    if len(past) < MIN_REF_YEARS:
        return None
    past = np.asarray(past)
    mean, sd = float(past.mean()), float(past.std(ddof=1))
    return {'value': value, 'normal': mean, 'z': (value - mean) / sd if sd > 0 else 0.0,
            'years': int(len(past)), 'past': past}


def _rain(series, months):
    a = _anomaly(series, months, 'sum')
    if a is None:
        return None
    from ..prediction_engine.physical_helpers import _fit_monthly_gamma
    alpha, _, beta, q = _fit_monthly_gamma({1: list(a['past'])})[1]
    g = scipy_stats.gamma.cdf(a['value'], alpha, scale=beta) if a['value'] > 0 else 0.0
    a['z'] = float(scipy_stats.norm.ppf(np.clip(q + (1 - q) * g, 1e-6, 1 - 1e-6)))   # SPI: rain is skewed
    a['pct_of_normal'] = 100 * a['value'] / a['normal'] if a['normal'] > 0 else None
    return a


def _satellite():
    """Basin-mean soil / vegetation anomalies from the map's Earth Engine layer."""
    try:
        from . import sentinel_tiles
        return sentinel_tiles.basin_anomalies()
    except Exception as exc:          # Earth Engine unreachable: leave them out
        logger.info('Satellite anomalies unavailable: %s', exc)
        return None


def build(region=None, satellite=True, monthly=None):
    """Anomaly signals of the Ichkeul basin up to the last month with grid data.

    `region` is accepted for the callers' sake; the grid covers the Ichkeul
    basin only. `monthly` (from basin_climate.basin_monthly) can be passed in for tests."""
    from .basin_climate import basin_monthly
    monthly = basin_monthly() if monthly is None else monthly
    signals = []
    last = None
    if not monthly.empty:
        monthly = monthly.dropna(subset=['P'])
        last = monthly.index[-1] if len(monthly) else None
    if last is not None:
        src = 'CHIRPS' + (' (provisional)' if monthly['provisional'].iloc[-1] else '')
        r3 = _rain(monthly['P'], 3)
        if r3:
            signals.append(_signal('rain_3m', r3, -1, 'mm', source=src, window_months=3))
        r1 = _rain(monthly['P'], 1)
        if r1:
            signals.append(_signal('rain_1m', r1, -1, 'mm', source=src, window_months=1))
        t = _anomaly(monthly['T'].dropna(), 1, 'mean')
        if t:
            signals.append(_signal('temperature', t, +1, '°C', source='ERA5-Land', window_months=1))
        e = _anomaly(monthly['PET'].dropna(), 1, 'sum')
        if e:
            signals.append(_signal('et0', e, +1, 'mm', source='FAO-56 (ERA5-Land)', window_months=1))

    sat = _satellite() if satellite else None
    soil_z = sat.get('soil_z') if sat else None
    if soil_z is not None:
        signals.append(_signal('soil', {'value': None, 'normal': None, 'z': soil_z}, -1, '',
                               source='ERA5-Land (daily)'))
    elif last is not None:
        sm = _anomaly(monthly['SM'].dropna(), 1, 'mean')
        if sm:
            signals.append(_signal('soil', {'value': None, 'normal': None, 'z': sm['z']}, -1, '',
                                   source='ERA5-Land (monthly)', window_months=1))
    if sat and sat.get('veg_z') is not None:
        signals.append(_signal('vegetation', {'value': None, 'normal': None, 'z': sat['veg_z']}, -1, '',
                               source='MODIS NDVI'))

    measured_to = (last.to_timestamp(how='end').date().isoformat() if last is not None else None)
    return {'version': 3, 'measured_to': measured_to, 'signals': signals}


LABELS = {
    'rain_3m': 'Rainfall, last 3 months', 'rain_1m': 'Rainfall, last month',
    'temperature': 'Temperature, last month', 'et0': 'Evaporative demand (ET0), last month',
    'soil': 'Soil moisture 0-28 cm', 'vegetation': 'Vegetation (NDVI)',
}


def strength(stress):
    """Words for a standard anomaly that points toward (+) or away from (-) drought."""
    a = abs(stress)
    if a < 0.5:
        return 'near normal'
    side = 'drier' if stress > 0 else 'wetter'
    return ('slightly ' if a < 1 else 'clearly ' if a < 2 else 'strongly ') + side


def signal_rows(breakdown):
    """(label, now vs normal, effect) rows for reports."""
    rows = []
    for s in breakdown.get('signals', []):
        if s['key'] in ('rain_3m', 'rain_1m'):
            now = f"{s['value']:.0f} mm vs {s['normal']:.0f} mm ({s.get('pct_of_normal', 0)}%)"
        elif s['key'] == 'temperature':
            now = f"{s['value']:.1f} vs {s['normal']:.1f} C ({s['diff']:+.1f} C)"
        elif s['key'] == 'et0':
            now = f"{s['value']:.0f} vs {s['normal']:.0f} mm ({s.get('diff_pct', 0):+d}%)"
        else:
            now = f"anomaly {s['z']:+.2f} sd"
        rows.append((LABELS[s['key']], now, strength(s['stress'])))
    return rows
