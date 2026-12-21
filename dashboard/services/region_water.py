"""Water balance of a region for the Analysis page's cards and chart.

The page used to read rainfall, ETc, soil water and crop stress from the
ClimateMetrics / SoilMetrics / AgriculturalMetrics tables, which are no
longer filled. These numbers now come from the same daily weather as the
farmers' watering plans (Open-Meteo, or its backups), at the region's
centre, and a FAO-56 daily root-zone balance under a reference crop
(grass, Kc = 1, 1 m of roots, nobody watering).
"""
import datetime as dt
import logging

from django.core.cache import cache

from . import irrigation_schedule as ir

logger = logging.getLogger(__name__)

ROOT_M = 1.0          # reference root zone
P_REF = 0.5           # FAO-56 depletion fraction for grass
SHOWN_DAYS = 14       # days drawn on the chart
CACHE_TTL = 3 * 3600


def _centre(region):
    if region.latitude is not None and region.longitude is not None:
        return float(region.latitude), float(region.longitude)
    pts = region.sample_points or []
    if pts:
        return (sum(p['lat'] for p in pts) / len(pts), sum(p['lon'] for p in pts) / len(pts))
    return None


def _weather(lat, lon):
    """Daily rain / ET0 at a point (the watering plans' weather, cached)."""
    return ir.fetch_daily_water(lat, lon)


def balance(region, today=None):
    """{rain_30d_mm, et0_mm_day, soil_water_pct, soil_water_mm, taw_mm,
    stress_pct, days: [{date, soil_water_mm, pct}]} or None when the region
    has no location or no weather is available."""
    today = today or dt.date.today()
    if region is None:
        return None
    key = f'region_water:{region.pk}:{today.isoformat()}'
    hit = cache.get(key)
    if hit is not None:
        return hit
    centre = _centre(region)
    if centre is None:
        return None
    rows = _weather(*centre)
    past = [r for r in rows or [] if r['date'] <= today and r.get('et0') is not None]
    if not past:
        return None

    awc, _, _ = ir.soil_awc(None, region)
    taw = awc * ROOT_M
    raw = P_REF * taw
    depl, ks, days = 0.0, 1.0, []
    for r in past:
        et0 = float(r['et0'])
        depl = min(max(depl - ir._peff_daily(r.get('precip'), et0), 0.0), taw)
        ks = 1.0 if depl <= raw else max((taw - depl) / (taw - raw), 0.0)
        depl = min(depl + ks * et0, taw)
        days.append({'date': r['date'].isoformat(), 'soil_water_mm': round(taw - depl, 1),
                     'pct': round(100 * (1 - depl / taw)) if taw else None})

    month_ago = today - dt.timedelta(days=30)
    rain_30d = sum(float(r.get('precip') or 0) for r in past if r['date'] > month_ago)
    out = {
        'rain_30d_mm': round(rain_30d, 1),
        'et0_mm_day': round(float(past[-1]['et0']), 1),
        'soil_water_mm': days[-1]['soil_water_mm'],
        'soil_water_pct': days[-1]['pct'],
        'taw_mm': round(taw),
        'stress_pct': round(100 * (1 - ks)),
        'days': days[-SHOWN_DAYS:],
    }
    cache.set(key, out, CACHE_TTL)
    return out
