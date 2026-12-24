"""Download SEAS5 monthly-mean precipitation (all members) over northern Tunisia.

    python scripts/seas5_download.py [--months 1 2 ...] [--test]

One NetCDF per (system, start month) in data/seas5_hindcast/. Hindcast
1981-2016 is system 5, 2017+ is system 51 (same model physics; C3S documents
the split). Lead months 1-6 (lead 1 = the month that starts at issue date).
"""
import argparse
from pathlib import Path

import cdsapi

OUT = Path(__file__).resolve().parent.parent / 'data' / 'seas5_hindcast'
AREA = [38.5, 8.5, 36.5, 11.0]   # N, W, S, E: covers the Ichkeul basin + margin
SYSTEMS = {'5': range(1981, 2017), '51': range(2017, 2026)}


def fetch(c, system, month, years, leads, target):
    c.retrieve('seasonal-monthly-single-levels', {
        'originating_centre': 'ecmwf', 'system': system,
        'variable': 'total_precipitation', 'product_type': 'monthly_mean',
        'year': [str(y) for y in years], 'month': f'{month:02d}',
        'leadtime_month': [str(l) for l in leads],
        'area': AREA, 'data_format': 'netcdf',
    }, str(target))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--months', type=int, nargs='*', default=list(range(1, 13)))
    ap.add_argument('--test', action='store_true')
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    c = cdsapi.Client()
    if a.test:
        fetch(c, '5', 1, [2000, 2001], [1, 2], OUT / 'test.nc')
        raise SystemExit
    for m in a.months:
        for system, years in SYSTEMS.items():
            t = OUT / f's{system}_m{m:02d}.nc'
            if t.exists():
                continue
            print('requesting', t.name, flush=True)
            fetch(c, system, m, years, range(1, 7), t)
