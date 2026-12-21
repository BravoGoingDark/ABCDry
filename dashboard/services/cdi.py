"""Combined Drought Indicator (CDI) for the 29 Ichkeul grid cells.

The same rule as the analysis map's Risk layer (sentinel_tiles.py, after the
European Drought Observatory), applied to each 0.1° cell instead of each pixel,
so the forecast map, the farmer map (web and phone) and the analysis map
cannot disagree:

    none     SPI-3 >= -1
    watch    SPI-3 < -1                                (rain is short)
    warning  watch and root-zone soil moisture z < -1  (the deficit reached the soil)
    alert    watch and vegetation (NDVI) z < -1        (plants are already stressed)

No weights: each signal is only compared with its own threshold. A missing
soil or vegetation value can never raise the level.

The inputs are the cell means of the layer's SPI-3 rank, soil z and
vegetation z (sentinel_tiles.cell_drought), cached once a day.
"""
from __future__ import annotations

import math

SPI_WATCH = -1.0     # SPI-3 below this: rain deficit (about 16 % of months)
Z_LIMIT = -1.0       # soil / vegetation anomaly below this: stressed
CLASSES = ('none', 'watch', 'warning', 'alert')
COLORS = {'none': '#38A88A', 'watch': '#E7A83B', 'warning': '#EE8434', 'alert': '#D96565'}
NEAREST_CELL_DEG = 0.15      # same reach as grid_risk.cell_headline


def classify(spi, soil, veg):
    """CDI class for one place from its SPI-3 and soil / vegetation anomalies (z).

    Returns None when SPI-3 is unknown (nothing can be said without the rain)."""
    if spi is None or (isinstance(spi, float) and math.isnan(spi)):
        return None
    if spi >= SPI_WATCH:
        return 'none'
    if veg is not None and veg < Z_LIMIT:
        return 'alert'
    if soil is not None and soil < Z_LIMIT:
        return 'warning'
    return 'watch'


def nearest_cell(cells, lat, lon):
    """Id of the cell whose centre is nearest to (lat, lon), or None outside the grid."""
    if not cells or lat is None or lon is None:
        return None
    cid, c = min(cells.items(), key=lambda kv: (kv[1]['lat'] - lat) ** 2 + (kv[1]['lon'] - lon) ** 2)
    if (c['lat'] - lat) ** 2 + (c['lon'] - lon) ** 2 > NEAREST_CELL_DEG ** 2:
        return None
    return cid


def build(raw, sections, areas_km2=None):
    """The API payload from the raw per-cell signals and the section geometry.

    raw       {'cells': {id: {'spi','soil','veg'}}, 'windows': {...}}  (sentinel_tiles.cell_drought)
    sections  [{'id','lat','lon','km2'}]                               (sentinel_tiles.basin_sections)
    """
    cells, counts, km2 = {}, {k: 0 for k in CLASSES}, {k: 0.0 for k in CLASSES}
    for s in sections:
        sig = (raw.get('cells') or {}).get(s['id']) or {}
        cls = classify(sig.get('spi'), sig.get('soil'), sig.get('veg'))
        cells[s['id']] = {'lat': s['lat'], 'lon': s['lon'], 'km2': s.get('km2'),
                          'spi': sig.get('spi'), 'soil': sig.get('soil'), 'veg': sig.get('veg'), 'class': cls}
        if cls:
            counts[cls] += 1
            km2[cls] += float(s.get('km2') or 0)
    known = [c['class'] for c in cells.values() if c['class']]
    worst = max(known, key=CLASSES.index) if known else None
    return {
        'available': True,
        'rule': {'spi_watch': SPI_WATCH, 'z_limit': Z_LIMIT},
        'colors': COLORS,
        'windows': raw.get('windows') or {},
        'cells': cells,
        'counts': counts,
        'cell_km2': {k: round(v, 1) for k, v in km2.items()},
        'areas_km2': areas_km2,          # pixel-exact areas of the analysis map, when known
        'worst': worst,
    }


def status(day=None):
    """Current CDI of every cell (Earth Engine, cached per day).

    Raises sentinel_tiles.SentinelUnavailable when Earth Engine cannot be reached."""
    from . import sentinel_tiles as s2
    raw = s2.cell_drought(day)
    return build(raw, s2.basin_sections(), (s2.day_meta(day) or {}).get('drought_km2'))


def farm_status(payload, lat, lon):
    """The CDI of the cell a point (a farm's centre) lies in, with its three signals."""
    cid = nearest_cell(payload.get('cells'), lat, lon)
    if cid is None:
        return None
    return {'cell': cid, **{k: payload['cells'][cid][k] for k in ('class', 'spi', 'soil', 'veg')}}
