"""Turn the downloaded SEAS5 NetCDFs into one small array on the 29 Ichkeul cells.

    python scripts/seas5_prepare.py

Output data/seas5_hindcast/seas5_cells.npz:
    rain   [issue, lead(6), member(25), cell]  mm per month, bilinear from the 1 deg grid
    issue  [issue]  yyyymm of the issue month (forecast starts on the 1st of it)
    cells  [cell]   ids S01..S29
Lead 1 is the issue month itself. Members above 25 (system 51) are dropped so the
hindcast (25 members) and the recent years have the same ensemble size.
Needs xarray + netCDF4, which the Django environment does not have; run it in a
scratch environment.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

ROOT = Path(__file__).resolve().parent.parent
DIR = ROOT / 'data' / 'seas5_hindcast'
GEOJSON = ROOT / 'static' / 'dashboard' / 'data' / 'ichkeul_basin.geojson'
NMEM, NLEAD = 25, 6


def cells():
    out = []
    for f in json.loads(GEOJSON.read_text(encoding='utf-8'))['features']:
        if f['properties'].get('kind') == 'section':
            ring = np.array(f['geometry']['coordinates'][0], float)
            out.append((f['properties']['id'], ring[:, 1].mean(), ring[:, 0].mean()))
    return sorted(out)


def main():
    cs = cells()
    lat = xr.DataArray([c[1] for c in cs], dims='cell')
    lon = xr.DataArray([c[2] for c in cs], dims='cell')
    rows = {}
    for f in sorted(DIR.glob('s*_m*.nc')):
        ds = xr.open_dataset(f)
        tm = 'forecast_reference_time' if 'forecast_reference_time' in ds.dims else 'time'
        lm = 'forecastMonth' if 'forecastMonth' in ds.dims else 'leadtime_month'
        da = ds['tprate'].isel(number=slice(0, NMEM)).interp(latitude=lat, longitude=lon)
        da = da.transpose(tm, lm, 'number', 'cell').load()
        for i, t0 in enumerate(pd.to_datetime(da[tm].values)):
            block = np.full((NLEAD, NMEM, len(cs)), np.nan, np.float32)
            for j, l in enumerate(da[lm].values):
                tgt = (pd.Timestamp(t0) + pd.DateOffset(months=int(l) - 1))
                block[int(l) - 1] = da.values[i, j] * 86400 * tgt.days_in_month * 1000   # m/s -> mm/month
            rows[t0.year * 100 + t0.month] = block
        print(f.name, len(rows), 'issues so far')
    issue = np.array(sorted(rows))
    np.savez_compressed(DIR / 'seas5_cells.npz', rain=np.stack([rows[i] for i in issue]),
                        issue=issue, cells=np.array([c[0] for c in cs]))
    print('saved', len(issue), 'issues; first', issue[0], 'last', issue[-1])


if __name__ == '__main__':
    main()
