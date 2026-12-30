"""History series for the Historical Observations page.

The page's old metric tables (ClimateMetrics, DroughtIndices,
HydrologyMetrics, ...) are no longer filled. When one holds nothing for the
metric asked, the page uses these measured or derived series instead:

* the basin grid (GridCellClimate: CHIRPS rain, ERA5-Land weather and soil
  water, monthly since 1981), as area-weighted means of its 29 cells, with
  FAO-56 ET0 per cell (drought_grid.prepare_frame), for the region the grid
  covers;
* the same rain, weather and soil water day by day (BasinDailyClimate), for
  windows of up to a year;
* SPEI and SPI of the basin, computed from the monthly series;
* the soil probe's readings, as daily means.

Nothing is generated: a metric without a source stays empty.
"""
import numpy as np
import pandas as pd
from django.core.cache import cache
from django.utils.translation import gettext as _

CACHE_TTL = 6 * 3600
_FRAME_KEY = 'history_series:basin_frame'

# (category, metric) -> column of the basin frame
GRID_COLUMNS = {
    ('climate', 'rainfall_mm'): 'P',
    ('climate', 'temperature_mean_c'): 'T',
    ('climate', 'temperature_max_c'): 'Tmax',
    ('climate', 'temperature_min_c'): 'Tmin',
    ('climate', 'relative_humidity_percent'): 'RH',
    ('climate', 'wind_speed_ms'): 'wind',
    ('climate', 'solar_radiation_mjm2day'): 'solar',
    ('climate', 'evapotranspiration_et0_mmday'): 'ET0',
    ('soil', 'moisture_content_percent'): 'SM_pct',
    ('drought', 'spei_1month'): 'spei1',
    ('drought', 'spei_3month'): 'spei3',
    ('drought', 'spei_12month'): 'spei12',
    ('drought', 'spi_1month'): 'spi1',
    ('drought', 'spi_3month'): 'spi3',
    ('hydrology', 'precipitation_mm'): 'P',
    ('hydrology', 'evapotranspiration_mm'): 'PET',
    ('hydrology', 'water_balance_percent'): 'WB_pct',
}

# (category, metric) -> BasinDailyClimate field. The indices and the water
# balance have no daily version: they are defined on monthly totals.
DAILY_FIELDS = {
    ('climate', 'rainfall_mm'): 'rain_mm',
    ('climate', 'temperature_mean_c'): 'tmean_c',
    ('climate', 'temperature_max_c'): 'tmax_c',
    ('climate', 'temperature_min_c'): 'tmin_c',
    ('climate', 'relative_humidity_percent'): 'rh_pct',
    ('climate', 'wind_speed_ms'): 'wind_ms',
    ('climate', 'solar_radiation_mjm2day'): 'solar_mj',
    ('climate', 'evapotranspiration_et0_mmday'): 'et0_mm',
    ('soil', 'moisture_content_percent'): 'soil_moisture',
    ('hydrology', 'precipitation_mm'): 'rain_mm',
    ('hydrology', 'evapotranspiration_mm'): 'et0_mm',
}
DAILY_MAX_SPAN = 366       # days; longer windows read better as months

PROBE_METRIC = ('soil', 'probe_moisture_percent')


def _sources():
    return {
        'P': _('CHIRPS satellite rain, mean of the 29 basin grid cells, monthly totals'),
        'T': _('ERA5-Land reanalysis, mean of the 29 basin grid cells, monthly means'),
        'ET0': _('FAO-56 Penman-Monteith from ERA5-Land, basin mean, monthly mean of daily values'),
        'PET': _('FAO-56 reference evapotranspiration from ERA5-Land, basin mean, monthly totals'),
        'SM_pct': _('ERA5-Land soil water (0-28 cm), basin mean, monthly'),
        'spei': _('SPEI of the basin: rain minus reference evapotranspiration, 1981-2010 reference, monthly'),
        'spi': _('SPI of the basin: CHIRPS rain, gamma fit, 1981-2010 reference, monthly'),
        'WB_pct': _('(rain - reference evapotranspiration) / reference evapotranspiration, basin, monthly'),
    }


def _source_for(col):
    s = _sources()
    if col in s:
        return s[col]
    if col.startswith('spei'):
        return s['spei']
    if col.startswith('spi'):
        return s['spi']
    return s['T']   # Tmax, Tmin, RH, wind, solar: ERA5-Land


def _spi(p, moy, k, ref):
    """SPI-k: k-month rain sums, gamma fit per calendar month on the reference
    years (with the share of dry sums), mapped to a standard normal."""
    from scipy import stats

    acc = p.rolling(k, min_periods=k).sum()
    out = pd.Series(np.nan, index=p.index)
    for m in range(1, 13):
        sel = moy == m
        r = acc[sel & ref].dropna()
        nz = r[r > 0]
        if len(r) < 15 or len(nz) < 10:
            continue
        q = float((r <= 0).mean())
        shape, _loc, scale = stats.gamma.fit(nz, floc=0)
        vals = acc[sel]
        cdf = q + (1 - q) * stats.gamma.cdf(vals.clip(lower=0), shape, scale=scale)
        z = stats.norm.ppf(np.clip(cdf, 1e-4, 1 - 1e-4))
        out[sel] = np.where(vals.isna(), np.nan, z)
    return out


def basin_frame():
    """Monthly basin means (P, PET, ET0, T, Tmax, Tmin, RH, wind, solar,
    SM_pct, WB_pct) and indices (spei1/3/12, spi1/3), indexed by month
    (pandas Period); None when the grid holds no data."""
    hit = cache.get(_FRAME_KEY)
    if hit is not None:
        return hit
    from ..models import GridCellClimate
    from ..prediction_engine import drought_grid as dg

    records = list(GridCellClimate.objects.values(
        'cell', 'month', 'precip_mm', 'tmax_c', 'tmin_c', 'tmean_c', 'tdew_c', 'wind_ms',
        'solar_mj', 'soil_moisture', 'provisional'))
    if not records:
        return None
    df = dg.prepare_frame(records)
    df['RH'] = np.clip(100 * dg._svp(df.tdew_c.astype(float)) / dg._svp(df['T']), 1, 100)
    df['Tmax'] = df.tmax_c.astype(float)
    df['Tmin'] = df.tmin_c.astype(float)
    df['wind'] = df.wind_ms.astype(float)
    df['solar'] = df.solar_mj.astype(float)
    km2 = {c['id']: float(c.get('km2') or 1.0) for c in dg.load_cells()}
    df['w'] = df.cell.map(km2).fillna(1.0)
    cols = ['P', 'PET', 'ET0', 'T', 'Tmax', 'Tmin', 'RH', 'wind', 'solar', 'SM']

    def wmean(g):
        out = {}
        for col in cols:
            ok = g[col].notna()
            out[col] = float(np.average(g.loc[ok, col], weights=g.loc[ok, 'w'])) if ok.any() else np.nan
        return pd.Series(out)

    basin = df.groupby('month').apply(wmean).sort_index()
    basin['SM_pct'] = basin['SM'] * 100
    basin['WB_pct'] = 100 * (basin['P'] - basin['PET']) / basin['PET'].where(basin['PET'] > 0)
    basin['D'] = basin['P'] - basin['PET']
    basin['moy'] = basin.index.month
    ref = pd.Series((basin.index.year >= dg.REF_START) & (basin.index.year <= dg.REF_END),
                    index=basin.index)
    for k in (1, 3, 12):
        basin[f'spei{k}'] = dg._spei_for_cell(basin, k, ref)
    for k in (1, 3):
        basin[f'spi{k}'] = _spi(basin['P'], basin['moy'], k, ref)
    cache.set(_FRAME_KEY, basin, CACHE_TTL)
    return basin


def _probe_points(region):
    from ..models import SoilProbeReading

    rows = SoilProbeReading.objects.filter(sensor__region=region).values_list(
        'measured_at', 'moisture_1', 'moisture_2', 'moisture_3')
    by_day = {}
    for at, *depths in rows:
        vals = [v for v in depths if v is not None]
        if vals:
            by_day.setdefault(at.date(), []).append(sum(vals) / len(vals))
    return [(d, sum(v) / len(v)) for d, v in sorted(by_day.items())]


def _daily_source(field):
    if field == 'rain_mm':
        return _('CHIRPS satellite rain, basin mean, daily totals; the most recent weeks are preliminary estimates (IMERG, Open-Meteo)')
    if field == 'et0_mm':
        return _('FAO-56 Penman-Monteith from ERA5-Land, basin mean, daily; the last days are preliminary (Open-Meteo)')
    if field == 'soil_moisture':
        return _('ERA5-Land reanalysis, basin mean, daily')
    return _('ERA5-Land reanalysis, basin mean, daily; the last days are preliminary (Open-Meteo)')


def daily_series(category, metric, region):
    """Same shape as series(), one value per day; None when the metric has no
    daily version or nothing daily is stored."""
    field = DAILY_FIELDS.get((category, metric))
    if field is None or region is None:
        return None
    from . import basin_climate
    if not basin_climate.covers(region):
        return None
    from ..models import BasinDailyClimate
    scale = 100 if field == 'soil_moisture' else 1
    pts = [(d, v * scale) for d, v in BasinDailyClimate.objects.filter(
        **{f'{field}__isnull': False}).order_by('day').values_list('day', field)]
    if not pts:
        return None
    return {'points': pts, 'resolution': 'daily', 'source': _daily_source(field)}


def series_for_window(category, metric, region, span_days=None, start=None):
    """Daily values for a window of up to a year that the daily record covers,
    monthly ones otherwise. `start` is the first day of a custom range."""
    if span_days is not None and span_days <= DAILY_MAX_SPAN:
        daily = daily_series(category, metric, region)
        if daily and (start is None or start >= daily['points'][0][0]):
            return daily
    return series(category, metric, region)


def series(category, metric, region):
    """{'points': [(date, value)], 'source': str, 'resolution': 'monthly'|'daily'}
    for a metric the old tables cannot give, or None when there is no source."""
    if region is None:
        return None
    if (category, metric) == PROBE_METRIC:
        pts = _probe_points(region)
        if not pts:
            return None
        return {'points': pts, 'resolution': 'daily',
                'source': _('Soil probe in the field, daily mean of its depths')}
    col = GRID_COLUMNS.get((category, metric))
    if col is None:
        return None
    from . import basin_climate
    if not basin_climate.covers(region):
        return None
    frame = basin_frame()
    if frame is None or col not in frame:
        return None
    s = frame[col].dropna()
    if s.empty:
        return None
    pts = [(p.to_timestamp().date(), float(v)) for p, v in s.items()]
    return {'points': pts, 'resolution': 'monthly', 'source': _source_for(col)}
