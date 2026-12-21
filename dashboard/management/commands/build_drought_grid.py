"""Fetch per-cell climate, verify and publish the gridded SPEI drought forecast.

    python manage.py build_drought_grid                 # incremental fetch + verify + forecast
    python manage.py build_drought_grid --no-fetch      # rebuild from stored data
    python manage.py build_drought_grid --no-verify     # reuse the last skill table (fast)

Safe to run as often as you like (the weekly job does). CHIRPS rain is
published ~6 weeks after month end, ERA5-Land ~10 days, so the newest months
are filled with ERA5-Land rain scaled to CHIRPS and flagged `provisional`;
the next run after CHIRPS publishes a month replaces them with the real rain.
"""
from datetime import date

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from dashboard.models import DroughtGridForecast, GridCellClimate
from dashboard.prediction_engine import drought_grid as dg

K = 273.15

STORED = ['precip_mm', 'precip_era5_mm', 'provisional', 'tmax_c', 'tmin_c', 'tmean_c', 'tdew_c',
          'wind_ms', 'solar_mj', 'soil_moisture']


def _month_list(start: date, end: date):
    out, y, m = [], start.year, start.month
    while (y, m) <= (end.year, end.month):
        out.append(f'{y}-{m:02d}-01')
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _c(v):
    return None if v is None else float(v) - K


def _row(r, precip, provisional):
    """A GridCellClimate from one Earth Engine row; `precip` is the rain to use."""
    u, v = r.get('u_component_of_wind_10m'), r.get('v_component_of_wind_10m')
    sm1, sm2 = r.get('volumetric_soil_water_layer_1'), r.get('volumetric_soil_water_layer_2')
    ssrd = r.get('surface_solar_radiation_downwards_sum')
    return GridCellClimate(
        cell=r['cell'], month=date.fromisoformat(r['month']),
        precip_mm=precip, precip_era5_mm=r.get('era5_rain'), provisional=provisional,
        tmax_c=_c(r.get('temperature_2m_max')),
        tmin_c=_c(r.get('temperature_2m_min')),
        tmean_c=_c(r.get('temperature_2m')),
        tdew_c=_c(r.get('dewpoint_temperature_2m')),
        wind_ms=(u ** 2 + v ** 2) ** 0.5 if None not in (u, v) else None,
        solar_mj=ssrd * 1e-6 if ssrd is not None else None,
        soil_moisture=(sm1 + sm2) / 2 if None not in (sm1, sm2) else None,
    )


def _save(objs):
    with transaction.atomic():
        GridCellClimate.objects.bulk_create(
            objs, batch_size=1000, update_conflicts=True, unique_fields=['cell', 'month'], update_fields=STORED)


class Command(BaseCommand):
    help = 'Build the 29-cell Ichkeul SPEI drought forecast (CHIRPS + ERA5-Land, ridge, walk-forward verified).'

    def add_arguments(self, parser):
        parser.add_argument('--no-fetch', action='store_true', help='Use stored cell data only')
        parser.add_argument('--refetch-months', type=int, default=3,
                            help='Re-download the last N final months (CHIRPS revisions)')
        parser.add_argument('--no-verify', action='store_true',
                            help='Reuse the skill table of the previous run')

    def handle(self, *args, **opts):
        log = lambda s: self.stdout.write(s)
        if not opts['no_fetch']:
            self._fetch(opts['refetch_months'], log)

        records = list(GridCellClimate.objects.values(
            'cell', 'month', 'precip_mm', 'precip_era5_mm', 'provisional', 'tmax_c', 'tmin_c', 'tmean_c',
            'tdew_c', 'wind_ms', 'solar_mj', 'soil_moisture'))
        if not records:
            raise CommandError('No grid cell data stored; run without --no-fetch first.')

        prev = DroughtGridForecast.objects.first()
        log('Verifying (expanding window) and forecasting...' if not opts['no_verify'] else 'Forecasting...')
        # Runs published with the scenario ensemble keep the ridge table in `skill_ridge`.
        payload = dg.run(records,
                         previous_skill=(prev.payload.get('skill_ridge') or prev.payload.get('skill')) if prev else None,
                         do_verify=not opts['no_verify'], log=log,
                         previous_scenario_skill=((prev.payload.get('scenarios') or {}).get('skill')
                                                  if prev else None))
        issue = date.fromisoformat(payload['issue_month'])
        DroughtGridForecast.objects.update_or_create(
            issue_month=issue, defaults={'payload': payload, 'model_version': payload['model_version']})
        skilful = {k: max([h for h in dg.LEADS if payload['skill'][f'{k}_{h}']['skilful']], default=0)
                   for k in dg.SCALES}
        prov = payload.get('provisional', {}).get('months') or []
        log(self.style.SUCCESS(
            f'Published forecast issued {issue:%Y-%m}'
            + (f' (rain for {", ".join(m[:7] for m in prov)} is provisional: ERA5-Land scaled to CHIRPS)' if prov else '')
            + '. Skilful lead (months): ' + ', '.join(f'SPEI-{k}: {v}' for k, v in skilful.items())))

    def _fetch(self, refetch, log):
        from dashboard.management.commands.backfill_climate_monthly import Command as Backfill
        import ee
        Backfill()._init_ee()

        end_chirps = dg.last_complete_chirps_month(ee)
        end_era5 = dg.last_complete_era5_month(ee)

        # 1. Final months: CHIRPS + ERA5-Land. Includes the last few (CHIRPS
        #    revisions) and every month still provisional, which CHIRPS now covers.
        final = GridCellClimate.objects.filter(provisional=False)
        last = final.order_by('-month').values_list('month', flat=True).first()
        if last:
            y, m = last.year, last.month - refetch + 1
            while m < 1:
                y, m = y - 1, m + 12
            start = date(y, m, 1)
            first_provisional = (GridCellClimate.objects.filter(provisional=True)
                                 .order_by('month').values_list('month', flat=True).first())
            if first_provisional:
                start = min(start, first_provisional)
        else:
            start = date(dg.REF_START, 1, 1)
        months = _month_list(start, end_chirps)
        if months:
            log(f'Fetching {len(months)} month(s) x 29 cells ({months[0][:7]} -> {months[-1][:7]}) from Earth Engine...')
            rows = dg.fetch_cell_months(ee, months, log=log)
            _save([_row(r, r.get('chirps'), False) for r in rows])
            log(f'Stored {len(rows)} cell-months.')
        else:
            log('CHIRPS months already up to date.')

        # 2. ERA5-Land rain of the older months (once), so it can be compared with CHIRPS.
        missing = list(GridCellClimate.objects.filter(precip_era5_mm__isnull=True, provisional=False)
                       .order_by('month').values_list('month', flat=True).distinct())
        if missing:
            log(f'Adding ERA5-Land rain for {len(missing)} stored month(s)...')
            got = {(r['cell'], r['month']): r.get('era5_rain')
                   for r in dg.fetch_era5_rain(ee, [d.isoformat() for d in missing], log=log)}
            objs = list(GridCellClimate.objects.filter(precip_era5_mm__isnull=True, provisional=False))
            for o in objs:
                o.precip_era5_mm = got.get((o.cell, o.month.isoformat()))
            GridCellClimate.objects.bulk_update(objs, ['precip_era5_mm'], batch_size=1000)

        # 3. Provisional months: after the last CHIRPS month, up to the last complete ERA5-Land month.
        ahead = _month_list(date(end_chirps.year + (end_chirps.month == 12), end_chirps.month % 12 + 1, 1), end_era5)
        if not ahead:
            return
        ratios = dg.rain_ratios(list(GridCellClimate.objects.filter(provisional=False).values(
            'cell', 'month', 'precip_mm', 'precip_era5_mm', 'provisional')))
        if len(ratios) < 12:
            log('Not enough CHIRPS / ERA5-Land overlap to scale ERA5-Land rain; no provisional month added.')
            return
        log(f'Provisional months {ahead[0][:7]} -> {ahead[-1][:7]}: ERA5-Land rain scaled to CHIRPS...')
        rows = dg.fetch_cell_months(ee, ahead, log=log, with_chirps=False)
        objs = []
        for r in rows:
            d = date.fromisoformat(r['month'])
            rain = dg.era5_to_chirps(r.get('era5_rain'), d, ratios)
            if rain is not None:
                objs.append(_row(r, rain, True))
        _save(objs)
        log(f'Stored {len(objs)} provisional cell-months.')
