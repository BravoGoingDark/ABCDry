"""Monthly climate of the Ichkeul basin from the 29-cell grid (GridCellClimate).

The grid is the project's one climate record: CHIRPS v2 rain and ERA5-Land
temperature, humidity, wind, radiation and soil water, monthly since 1981,
for the 29 0.1-degree sections of the basin (see prediction_engine/drought_grid).
Basin values are area-weighted means of the cells. ET0 is FAO-56
Penman-Monteith per cell (drought_grid.prepare_frame).

Used for the risk signals (risk_breakdown), the crop and irrigation climatology
(crop_suitability), the weather-forecast normals and the farm-to-region match.
"""
import numpy as np
import pandas as pd
from django.core.cache import cache

GRID_REGION_NAME = 'Ichkeul'     # the region the grid covers
NORMAL_YEARS = 30                # climatology: the last 30 complete years
CACHE_TTL = 6 * 3600


def basin_monthly():
    """Basin-mean monthly P (mm), PET (mm), T, Tmax, Tmin (C) and SM (m3/m3),
    indexed by month (pandas Period). Empty frame when the grid has no data."""
    from ..models import GridCellClimate
    from ..prediction_engine import drought_grid as dg

    records = list(GridCellClimate.objects.values(
        'cell', 'month', 'precip_mm', 'tmax_c', 'tmin_c', 'tmean_c', 'tdew_c', 'wind_ms',
        'solar_mj', 'soil_moisture', 'provisional'))
    if not records:
        return pd.DataFrame()
    df = dg.prepare_frame(records)
    km2 = {c['id']: float(c.get('km2') or 1.0) for c in dg.load_cells()}
    df['w'] = df.cell.map(km2).fillna(1.0)
    df['Tmax'] = df.tmax_c.astype(float)
    df['Tmin'] = df.tmin_c.astype(float)

    def wmean(g):
        out = {}
        for col in ('P', 'PET', 'T', 'Tmax', 'Tmin', 'SM'):
            ok = g[col].notna()
            out[col] = float(np.average(g.loc[ok, col], weights=g.loc[ok, 'w'])) if ok.any() else np.nan
        out['provisional'] = bool(g['provisional'].any())
        return pd.Series(out)

    return df.groupby('month').apply(wmean).sort_index()


def covers(region):
    """True when `region` is the area the grid describes and the grid has data."""
    from ..models import GridCellClimate
    return (region is not None and str(region.name).strip().lower() == GRID_REGION_NAME.lower()
            and GridCellClimate.objects.exists())


def grid_region():
    """The Region the grid covers, or None when it is missing or the grid is empty."""
    from ..models import GridCellClimate, Region
    if not GridCellClimate.objects.exists():
        return None
    return Region.objects.filter(name__iexact=GRID_REGION_NAME).first()


def normals():
    """Per calendar month (1-12) over the last NORMAL_YEARS complete years:
    rain_mean, rain_p25 (mm/month), tmax, tmin, tmean (C), et0 (mm/day);
    plus '_meta': {'years': 'YYYY-YYYY', 'n_months'}. None without grid data."""
    hit = cache.get('basin_climate:normals')
    if hit:
        return hit
    m = basin_monthly()
    if m.empty:
        return None
    m = m[~m['provisional']].dropna(subset=['P'])
    years = sorted({p.year for p in m.index if (m.index.month[m.index.year == p.year].size == 12)})
    if not years:
        return None
    last = years[-1]
    first = max(years[0], last - NORMAL_YEARS + 1)
    m = m[(m.index.year >= first) & (m.index.year <= last)]
    out = {}
    for month, g in m.groupby(m.index.month):
        out[int(month)] = {
            'rain_mean': float(g['P'].mean()),
            'rain_p25': float(g['P'].quantile(0.25)),
            'tmax': float(g['Tmax'].mean()),
            'tmin': float(g['Tmin'].mean()),
            'tmean': float(g['T'].mean()),
            'et0': float((g['PET'] / g.index.days_in_month).mean()),
        }
    if len(out) < 12:
        return None
    out['_meta'] = {'years': f'{first}-{last}', 'n_months': int(len(m)),
                    'source': 'CHIRPS + ERA5-Land, Ichkeul basin grid'}
    cache.set('basin_climate:normals', out, CACHE_TTL)
    return out
