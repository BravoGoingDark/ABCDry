"""Daily climate of the Ichkeul basin, for the Historical page.

    python manage.py sync_daily_climate              # first run: 5 years; then the last weeks
    python manage.py sync_daily_climate --days 30    # only the last 30 days

Basin means from Google Earth Engine:
  * weather and soil water: ERA5-Land, about a week behind today;
  * rain: CHIRPS, published weeks after the month ends; until then the
    near-real-time IMERG estimate, a day or two behind.
Open-Meteo fills the days neither has yet, up to yesterday (not soil water:
its values follow ERA5-Land too loosely). Every preliminary value is replaced
as soon as the better source is out.

The drought indices and the forecast do not use this table: they are monthly
(GridCellClimate).
"""
import math
import time
from datetime import date, timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from ...models import BasinDailyClimate
from ...prediction_engine import drought_grid as dg
from ...prediction_engine.physical_helpers import fao56_et0

FIRST_RUN_DAYS = 5 * 366
REFRESH_DAYS = 75          # long enough for CHIRPS to replace every IMERG day
IMERG_REVISED_DAYS = 7     # IMERG days read again: its first estimates get revised
FIELDS = ['rain_mm', 'rain_source', 'weather_source', 'tmax_c', 'tmin_c', 'tmean_c', 'rh_pct', 'wind_ms',
          'solar_mj', 'et0_mm', 'soil_moisture']


def days_to_fetch(today, newest):
    """How many days back to read: everything on a first run, otherwise the
    refresh window plus whatever was missed since the newest stored day."""
    if newest is None:
        return FIRST_RUN_DAYS
    return min(FIRST_RUN_DAYS, REFRESH_DAYS + max(0, (today - newest).days))


def weather_values(p, day, lat):
    """Model fields from one ERA5-Land day (Earth Engine band means)."""
    def c(k):
        return None if p.get(k) is None else p[k] - 273.15

    tmax, tmin, tmean, tdew = (c(k) for k in ('temperature_2m_max', 'temperature_2m_min',
                                              'temperature_2m', 'dewpoint_temperature_2m'))
    u, v = p.get('u_component_of_wind_10m'), p.get('v_component_of_wind_10m')
    ssrd = p.get('surface_solar_radiation_downwards_sum')
    sm1, sm2 = p.get('volumetric_soil_water_layer_1'), p.get('volumetric_soil_water_layer_2')
    out = {
        'tmax_c': tmax, 'tmin_c': tmin, 'tmean_c': tmean,
        'rh_pct': None if None in (tmean, tdew) else float(
            min(100.0, max(1.0, 100 * dg._svp(tdew) / dg._svp(tmean)))),
        'wind_ms': None if None in (u, v) else math.hypot(u, v),
        'solar_mj': None if ssrd is None else ssrd * 1e-6,
        'soil_moisture': None if None in (sm1, sm2) else (sm1 + sm2) / 2,
    }
    need = (tmax, tmin, out['solar_mj'], out['rh_pct'], out['wind_ms'])
    out['et0_mm'] = None if None in need else max(0.0, float(
        fao56_et0(*need, lat, day.timetuple().tm_yday)))
    return out


def fetch(ee, collection, bands, days, chunk, log, half_hourly=False):
    """{day: {band: basin mean}} for the days the collection fully covers."""
    basin = dg._cell_collection(ee).geometry().dissolve(100)
    ic = ee.ImageCollection(collection).select(bands)
    # A day not published yet has no image: fully masked bands keep the reducer happy.
    blank = ee.Image.constant([0] * len(bands)).rename(bands).updateMask(0).toFloat()

    def one(iso):
        start = ee.Date(iso)
        imgs = ic.filterDate(start, start.advance(1, 'day'))
        img = ee.Image(imgs.merge(ee.ImageCollection([blank])).sum())
        means = img.reduceRegion(ee.Reducer.mean(), basin, 5000)
        return ee.Feature(None, means).set({'day': iso, 'n': imgs.size()})

    out = {}
    for i in range(0, len(days), chunk):
        part = [d.isoformat() for d in days[i:i + chunk]]
        for attempt in range(5):
            try:
                res = ee.FeatureCollection(ee.List(part).map(one)).getInfo()
                break
            except ee.EEException as exc:
                log(f'  Earth Engine busy ({exc}); retrying')
                time.sleep(5 * (attempt + 1))
        else:
            raise RuntimeError(f'Earth Engine fetch failed for {part[0]}')
        for f in res['features']:
            p = f['properties']
            if p['n'] == (48 if half_hourly else 1):      # an unfinished day would read too dry
                out[date.fromisoformat(p['day'])] = p
        log(f'  {collection}: {part[0]} -> {part[-1]}')
    return out


METEO_DAILY = {'temperature_2m_max': 'tmax_c', 'temperature_2m_min': 'tmin_c', 'temperature_2m_mean': 'tmean_c',
               'relative_humidity_2m_mean': 'rh_pct', 'wind_speed_10m_mean': 'wind_ms',
               'shortwave_radiation_sum': 'solar_mj', 'precipitation_sum': 'rain_mm'}
METEO_ALIGNED = ('tmax_c', 'tmin_c', 'tmean_c', 'rh_pct', 'wind_ms')


def fetch_meteo(cells, today):
    """{day: {field: basin mean}} from Open-Meteo for the last weeks, today excluded."""
    from ...services.weather_forecast import open_meteo_get
    data = open_meteo_get({
        'latitude': ','.join(f'{c["lat"]:.3f}' for c in cells),
        'longitude': ','.join(f'{c["lon"]:.3f}' for c in cells),
        'daily': ','.join(METEO_DAILY), 'past_days': 45, 'forecast_days': 1,
        'timezone': 'GMT', 'wind_speed_unit': 'ms'})
    weights = [float(c.get('km2') or 1.0) for c in cells]
    out = {}
    for i, iso in enumerate(data[0]['daily']['time']):
        day = date.fromisoformat(iso)
        if day >= today:
            continue
        for name, field in METEO_DAILY.items():
            vals = [(p['daily'][name][i], w) for p, w in zip(data, weights) if p['daily'][name][i] is not None]
            if vals:
                out.setdefault(day, {})[field] = sum(v * w for v, w in vals) / sum(w for _v, w in vals)
    return out


def align_meteo(meteo, stored, lat):
    """Shift Open-Meteo by its mean difference with ERA5-Land over the days
    both have (`stored`: {day: row}), so the curve does not step where the
    source changes; then add ET0. Fewer than 10 common days: no shift."""
    out = {d: dict(v) for d, v in meteo.items()}
    for f in METEO_ALIGNED:
        diff = [meteo[d][f] - getattr(r, f) for d, r in stored.items()
                if f in meteo.get(d, {}) and getattr(r, f) is not None]
        if len(diff) >= 10:
            shift = sum(diff) / len(diff)
            for v in out.values():
                if f in v:
                    v[f] -= shift
    for d, v in out.items():
        if 'rh_pct' in v:
            v['rh_pct'] = min(100.0, max(1.0, v['rh_pct']))
        if 'wind_ms' in v:
            v['wind_ms'] = max(0.0, v['wind_ms'])
        need = [v.get(k) for k in ('tmax_c', 'tmin_c', 'solar_mj', 'rh_pct', 'wind_ms')]
        if None not in need:
            v['et0_mm'] = max(0.0, float(fao56_et0(*need, lat, d.timetuple().tm_yday)))
    return out


def save_meteo(days, meteo, lat):
    """Fill only what the satellite record and ERA5-Land do not have yet."""
    rows = {r.day: r for r in BasinDailyClimate.objects.filter(day__in=set(days) | set(meteo))}
    aligned = align_meteo(meteo, {d: r for d, r in rows.items() if r.weather_source == 'ERA5'}, lat)
    changed = []
    for d in days:
        vals = dict(aligned.get(d, {}))
        rain = vals.pop('rain_mm', None)
        row = rows.get(d) or BasinDailyClimate(day=d)
        if row.weather_source == 'ERA5':
            vals = {}
        elif vals:
            vals['weather_source'] = 'METEO'
        if rain is not None and row.rain_source not in ('CHIRPS', 'IMERG'):
            vals.update(rain_mm=max(0.0, rain), rain_source='METEO')
        if vals:
            for k, v in vals.items():
                setattr(row, k, v)
            changed.append(row)
    _write(changed)
    return len(changed)


def _write(rows):
    BasinDailyClimate.objects.bulk_create(
        rows, batch_size=500, update_conflicts=True, unique_fields=['day'], update_fields=FIELDS)


def save(days, weather, chirps, imerg, lat):
    """Merge what was read into the table. A source that has nothing for a day
    never erases a stored value, and IMERG never replaces CHIRPS."""
    rows = {r.day: r for r in BasinDailyClimate.objects.filter(day__in=days)}
    changed = []
    for d in days:
        vals = {}
        if d in weather:
            vals.update({k: v for k, v in weather_values(weather[d], d, lat).items() if v is not None})
            if vals:
                vals['weather_source'] = 'ERA5'
        row = rows.get(d) or BasinDailyClimate(day=d)
        rain = (chirps.get(d) or {}).get('precipitation')
        if rain is not None:
            vals.update(rain_mm=max(0.0, rain), rain_source='CHIRPS')
        elif row.rain_source != 'CHIRPS':
            rate = (imerg.get(d) or {}).get('precipitation')       # sum of 48 half-hour rates, mm/h
            if rate is not None:
                vals.update(rain_mm=max(0.0, rate * 0.5), rain_source='IMERG')
        if vals:
            for k, v in vals.items():
                setattr(row, k, v)
            changed.append(row)
    _write(changed)
    return len(changed)


class Command(BaseCommand):
    help = 'Fetch the daily basin rain, weather and soil water shown on the Historical page.'

    def add_arguments(self, parser):
        parser.add_argument('--days', type=int, help='days back from today (default: automatic)')

    def handle(self, *args, **opts):
        import ee
        from .backfill_climate_monthly import Command as Climate
        Climate()._init_ee()

        today = timezone.now().date()
        newest = BasinDailyClimate.objects.order_by('-day').values_list('day', flat=True).first()
        n = opts['days'] or days_to_fetch(today, newest)
        days = [today - timedelta(days=i) for i in range(n, 0, -1)]
        log = self.stdout.write
        cells = dg.load_cells()
        lat = sum(c['lat'] for c in cells) / len(cells)

        weather = fetch(ee, 'ECMWF/ERA5_LAND/DAILY_AGGR', dg.ERA_BANDS, days, 120, log)
        chirps = fetch(ee, 'UCSB-CHG/CHIRPS/DAILY', ['precipitation'], days, 180, log)
        # 48 images a day: read IMERG only for the recent days CHIRPS lacks.
        have = set(BasinDailyClimate.objects.filter(rain_source='IMERG').values_list('day', flat=True))
        waiting = [d for d in days[-REFRESH_DAYS:] if d not in chirps
                   and (d not in have or (today - d).days <= IMERG_REVISED_DAYS)]
        imerg = fetch(ee, 'NASA/GPM_L3/IMERG_V07', ['precipitation'], waiting, 15, log,
                      half_hourly=True) if waiting else {}
        saved = save(days, weather, chirps, imerg, lat)
        try:
            recent = save_meteo(days[-45:], fetch_meteo(cells, today), lat)
            log(f'  Open-Meteo: {recent} recent days filled')
        except Exception as exc:      # preliminary values only: never fail the update for them
            log(f'  Open-Meteo not available ({exc}); the newest days wait for the satellite record')

        def last(field):
            return BasinDailyClimate.objects.filter(**{f'{field}__isnull': False}).order_by(
                '-day').values_list('day', flat=True).first()
        log(f'Daily climate: {saved} days saved; rain up to {last("rain_mm")}, '
            f'weather up to {last("tmean_c")}.')
