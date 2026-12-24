"""Does ECMWF SEAS5 rainfall improve the SPEI scenario forecast? Hindcast experiment.

    python scripts/seas5_download.py        # CDS download (needs ~/.cdsapirc)
    python scripts/seas5_prepare.py         # NetCDF -> data/seas5_hindcast/seas5_cells.npz
    python manage.py benchmark_seas5

Three ensembles are scored on exactly the same issue months and cells, with the
protocol of drought_grid.verify (issues 2011 -> last year):

  scenarios  the published forecast: the next 12 months replay each past year
  seas5      SEAS5 rain (25 members, bias-corrected) for leads 1-6, then a past
             year for leads 7-12 (the extrapolation Lines & Werner 2025 use)
  mixed      scenarios + seas5 members pooled

Bias correction follows Lines & Werner 2025: gamma quantile mapping to CHIRPS,
per cell, target calendar month and lead. It is refit every test year on target
months that ended before that year started, so nothing scored is ever seen.

Scores: MSSS, AUC (drought = SPEI <= -1), CRPS of the full ensemble and CRPSS
against climatology N(0, 1), plus the CRPS/MSSS gap to `scenarios` with a 90 %
block bootstrap over test years. A first table checks the rain itself.
Rain and SPEI are also scored separately for wet (Oct-Apr) and dry (May-Sep) target
months, because SEAS5 skill is concentrated in the rainy season in semi-arid regions.
"""
import json
import time
from pathlib import Path

import numpy as np
from django.conf import settings
from django.core.management.base import BaseCommand
from scipy import stats
from sklearn.metrics import roc_auc_score

from dashboard.models import GridCellClimate
from dashboard.prediction_engine import drought_grid as dg

from .benchmark_drought_grid import N_BOOT, _boot_msss_gap

NLEAD = 6
NMEM = 25
THR = 0.1            # mm: below this a month counts as dry
MIN_YEARS = 15
METHODS = ('scenarios', 'seas5', 'mixed')
SHOW_LEADS = (1, 2, 3, 4, 5, 6, 9, 12)
WET = (10, 11, 12, 1, 2, 3, 4)   # rainy season of the target month; May-Sep is the dry season
SEASON_LEADS = (1, 2, 3, 6)


# --------------------------------------------------------------------------- #
# Bias correction (gamma quantile mapping, zero-inflated)
# --------------------------------------------------------------------------- #

def _gamma_mom(x):
    """x [cell, n] -> p0, shape, scale per cell (method of moments on the wet months)."""
    wet = x >= THR
    nw = wet.sum(axis=1)
    p0 = 1 - nw / x.shape[1]
    xw = np.where(wet, x, 0.0)
    mean = xw.sum(axis=1) / np.maximum(nw, 1)
    var = (np.where(wet, (x - mean[:, None]) ** 2, 0.0)).sum(axis=1) / np.maximum(nw - 1, 1)
    mean, var = np.maximum(mean, 1e-3), np.maximum(var, 1e-3)
    return p0, mean ** 2 / var, var / mean


def fit_maps(P, S, moys, cutoff):
    """Mapping parameters from every (issue, lead) whose target index is <= cutoff.

    Returns maps[(moy, lead)] = dict(forecast params, observed params, obs sample [cell, n]).
    """
    T = P.shape[1]
    maps = {}
    for lead in range(NLEAD):
        tt = np.arange(T)
        tgt = tt + lead
        ok = (tgt <= cutoff) & (tgt < T) & ~np.isnan(S[tt.clip(0, T - 1), lead]).any(axis=(1, 2))
        for moy in range(1, 13):
            sel = tt[ok & (moys[np.minimum(tgt, T - 1)] == moy)]
            if len(sel) < MIN_YEARS:
                continue
            F = S[sel, lead].transpose(2, 0, 1).reshape(S.shape[3], -1)      # [cell, year*member]
            O = P[:, sel + lead]                                             # [cell, year]
            good = ~np.isnan(O).any(axis=0)
            if good.sum() < MIN_YEARS:
                continue
            O = O[:, good]
            maps[(moy, lead)] = {'f': _gamma_mom(F), 'o': _gamma_mom(O), 'obs': O, 'mean': O.mean(axis=1)}
    return maps


def correct(x, m):
    """x [member, cell] raw SEAS5 rain -> bias-corrected rain, same shape."""
    p0f, kf, sf = (a[None, :] for a in m['f'])
    p0o, ko, so = (a[None, :] for a in m['o'])
    u = p0f + (1 - p0f) * stats.gamma.cdf(np.maximum(x, THR), kf, scale=sf)
    u = np.where(x < THR, p0f * 0.5, u)
    u = np.clip(u, 1e-6, 1 - 1e-6)
    y = stats.gamma.ppf(np.clip((u - p0o) / np.maximum(1 - p0o, 1e-6), 1e-6, 1 - 1e-6), ko, scale=so)
    return np.where(u <= p0o, 0.0, y)


# --------------------------------------------------------------------------- #
# Scores
# --------------------------------------------------------------------------- #

def crps_ens(e, o):
    """CRPS of an ensemble e [cell, member] against o [cell] -> [cell]."""
    m = e.shape[1]
    es = np.sort(e, axis=1)
    spread = (2.0 / m ** 2) * (es * (2 * np.arange(1, m + 1) - m - 1)).sum(axis=1)
    return np.abs(e - o[:, None]).mean(axis=1) - 0.5 * spread


def crps_norm01(o):
    return o * (2 * stats.norm.cdf(o) - 1) + 2 * stats.norm.pdf(o) - 1 / np.sqrt(np.pi)


def _boot_gap(a, b, years, rng):
    """90 % block-bootstrap interval (by test year) of mean(a) - mean(b)."""
    uy = np.unique(years)
    yi = np.searchsorted(uy, years)
    sa, sb = np.bincount(yi, a, len(uy)), np.bincount(yi, b, len(uy))
    n = np.bincount(yi, minlength=len(uy)).astype(float)
    w = np.stack([np.bincount(d, minlength=len(uy)) for d in rng.integers(0, len(uy), (N_BOOT, len(uy)))])
    gap = (w @ sa - w @ sb) / (w @ n)
    return [float(np.percentile(gap, 5)), float(np.percentile(gap, 95))]


class Command(BaseCommand):
    help = 'Hindcast experiment: SEAS5 rainfall in the SPEI scenario ensemble.'

    def add_arguments(self, parser):
        parser.add_argument('--scales', type=int, nargs='*', default=list(dg.SCALES))
        parser.add_argument('--npz', default=str(Path(settings.BASE_DIR) / 'data' / 'seas5_hindcast' / 'seas5_cells.npz'))
        parser.add_argument('--out', default=str(Path(settings.BASE_DIR) / 'data' / 'seas5_hindcast' / 'results.json'))

    def handle(self, *args, **opts):
        log = lambda s='': self.stdout.write(s)
        t0 = time.time()
        records = list(GridCellClimate.objects.values(
            'cell', 'month', 'precip_mm', 'tmax_c', 'tmin_c', 'tmean_c', 'tdew_c',
            'wind_ms', 'solar_mj', 'soil_moisture', 'provisional'))
        df = dg.add_indices(dg.prepare_frame(records))
        arr = dg.scenario_arrays(df)
        months, years, moys = arr['months'], arr['years'], arr['moys']
        T, ncell = len(months), len(arr['cells'])
        P = arr['P']

        z = np.load(opts['npz'])
        if list(z['cells']) != list(arr['cells']):
            raise SystemExit('cell order differs between the SEAS5 file and the database')
        S = np.full((T, NLEAD, NMEM, ncell), np.nan, np.float32)
        y0, m0 = months[0].year, months[0].month
        for i, ym in enumerate(z['issue']):
            idx = (ym // 100 - y0) * 12 + (ym % 100 - m0)
            if 0 <= idx < T:
                S[idx] = z['rain'][i]
        have = ~np.isnan(S).any(axis=(1, 2, 3))
        log(f'SEAS5 issues: {have.sum()}  ({months[np.where(have)[0][0]]} .. {months[np.where(have)[0][-1]]}); '
            f'database months {months[0]} .. {months[-1]}')

        scales = [k for k in opts['scales'] if k in dg.SCALES]
        leads = list(dg.LEADS)
        keys = [(k, h) for k in scales for h in leads]
        store = {key: {m: {'o': [], 'med': [], 'p': [], 'lo': [], 'hi': [], 'crps': [], 'yr': [], 'mo': []}
                       for m in METHODS} for key in keys}
        rain = {l: {'o': [], 'e': [], 'ref': [], 'crps': [], 'crps_ref': [], 'yr': [], 'mo': []} for l in range(NLEAD)}

        maps_by_year = {}
        last = int(years[-1])
        n_used = 0
        for t in range(T - 1):
            yr = int(years[t])
            if yr < dg.VERIFY_START or not have[t + 1]:
                continue
            if yr not in maps_by_year:
                cutoff = int(np.where((years == yr - 1) & (moys == 12))[0][0])    # target months before this year
                maps_by_year[yr] = fit_maps(P, S, moys, cutoff)
                log(f'  bias maps for test year {yr}: {len(maps_by_year[yr])} (month, lead) fits')
            maps = maps_by_year[yr]
            # forecast issued on the 1st of month t+1: lead 1 is month t+1
            seas = np.full((NLEAD, NMEM, ncell), np.nan)
            okm = True
            for l in range(NLEAD):
                m = maps.get((int((moys[t] + l) % 12 + 1), l))
                if m is None:
                    okm = False
                    break
                seas[l] = correct(S[t + 1, l].astype(float), m)
            if not okm:
                continue
            seas_c = seas.transpose(2, 1, 0)                                 # [cell, member, lead]
            ens = {'scenarios': dg.scenario_ensemble(arr, t),
                   'seas5': dg.scenario_ensemble(arr, t, seas=seas_c),
                   'mixed': dg.scenario_ensemble(arr, t, seas=seas_c, mix=True)}
            if any(v is None for v in ens.values()):
                continue
            n_used += 1

            # ---- rain skill (leads with an observed month)
            for l in range(NLEAD):
                if t + 1 + l >= T:
                    continue
                o = P[:, t + 1 + l]
                if np.isnan(o).any():
                    continue
                m = maps[(int(moys[t + 1 + l]), l)]
                e = seas[l].T                                                # [cell, member]
                r = rain[l]
                r['o'].append(o - m['mean']); r['e'].append(e.mean(axis=1) - m['mean'])
                r['crps'].append(crps_ens(e, o)); r['crps_ref'].append(crps_ens(m['obs'], o))
                r['yr'].append(np.full(ncell, yr)); r['mo'].append(np.full(ncell, moys[t + 1 + l]))

            # ---- SPEI scores
            for k in scales:
                for h in leads:
                    if t + h >= T:
                        continue
                    o = arr['spei'][k][:, t + h]
                    for name, en in ens.items():
                        e = en['spei'][k][:, :, h - 1]
                        ok = ~np.isnan(o) & ~np.isnan(e).any(axis=1)
                        if not ok.any():
                            continue
                        s = store[(k, h)][name]
                        s['o'].append(o[ok]); s['med'].append(np.median(e[ok], axis=1))
                        s['p'].append((e[ok] <= dg.DROUGHT_THRESHOLD).mean(axis=1))
                        s['lo'].append(np.percentile(e[ok], 10, axis=1)); s['hi'].append(np.percentile(e[ok], 90, axis=1))
                        s['crps'].append(crps_ens(e[ok], o[ok])); s['yr'].append(np.full(ok.sum(), yr))
                        s['mo'].append(np.full(ok.sum(), moys[t + h]))
        log(f'issue months scored: {n_used}  ({time.time() - t0:.0f}s)\n')
        if not n_used:
            raise SystemExit('no usable issue months: is the SEAS5 download complete?')

        rng = np.random.default_rng(0)
        res = {'rain': {}, 'spei': {}, 'n_issue_months': n_used}

        # ---- rain table
        log('RAIN  (bias-corrected SEAS5 vs CHIRPS, test years %d-%d, all 29 cells)' % (dg.VERIFY_START, last))
        log('lead   r(ens mean vs obs anomaly)   CRPSS vs climatology')
        for l in range(NLEAD):
            r = rain[l]
            if not r['o']:
                continue
            o, e = (np.concatenate(r[k]) for k in ('o', 'e'))
            crps, ref = np.concatenate(r['crps']), np.concatenate(r['crps_ref'])
            res['rain'][l + 1] = {'r': float(np.corrcoef(o, e)[0, 1]), 'crpss': float(1 - crps.mean() / ref.mean())}
            log(f'  {l + 1}      {res["rain"][l + 1]["r"]:+.2f}                        {res["rain"][l + 1]["crpss"]:+.2f}')

        # ---- rain by season of the target month
        log('\nRAIN by season of the target month   (r / CRPSS vs climatology)')
        log('lead   wet Oct-Apr          dry May-Sep')
        res['rain_season'] = {}
        for l in range(NLEAD):
            r = rain[l]
            if not r['o']:
                continue
            o, e, mo = (np.concatenate(r[k]) for k in ('o', 'e', 'mo'))
            crps, ref = np.concatenate(r['crps']), np.concatenate(r['crps_ref'])
            row = {}
            for nm, sel in (('wet', np.isin(mo, WET)), ('dry', ~np.isin(mo, WET))):
                if sel.sum() > 10:
                    row[nm] = {'r': float(np.corrcoef(o[sel], e[sel])[0, 1]), 'crpss': float(1 - crps[sel].mean() / ref[sel].mean())}
            res['rain_season'][l + 1] = row
            fmt = lambda d: f'{d["r"]:+.2f} / {d["crpss"]:+.2f}' if d else 'n/a'
            log(f'  {l + 1}     {fmt(row.get("wet")):<20} {fmt(row.get("dry"))}')

        # ---- SPEI table
        for k in scales:
            log(f'\nSPEI-{k}   (MSSS / AUC / CRPSS vs N(0,1) / 80% coverage;  gap = seas5 or mixed minus scenarios, 90% CI)')
            log('lead  method      MSSS   AUC   CRPSS  cov80 |  CRPS gap vs scenarios            MSSS gap vs scenarios')
            for h in leads:
                s = store[(k, h)]
                if not s['scenarios']['o']:
                    continue
                cat = {m: {a: np.concatenate(v) for a, v in s[m].items()} for m in METHODS}
                base = cat['scenarios']
                for name in METHODS:
                    c = cat[name]
                    o = c['o']
                    ev = (o <= dg.DROUGHT_THRESHOLD).astype(int)
                    msss = 1 - np.mean((o - c['med']) ** 2) / np.mean(o ** 2)
                    auc = float(roc_auc_score(ev, c['p'])) if 0 < ev.sum() < len(ev) else None
                    crpss = 1 - c['crps'].mean() / crps_norm01(o).mean()
                    cov = float(np.mean((o >= c['lo']) & (o <= c['hi'])))
                    e = {'msss': float(msss), 'auc': auc, 'crpss': float(crpss), 'coverage80': cov, 'n': int(len(o))}
                    if name != 'scenarios':
                        e['crps_gap'] = _boot_gap(c['crps'], base['crps'], c['yr'], rng)      # < 0: better than scenarios
                        e['msss_gap'] = _boot_msss_gap(o, c['med'], base['med'], c['yr'], rng)  # > 0: better
                    res['spei'][f'{k}_{h}_{name}'] = e
                    if h in SHOW_LEADS:
                        gap = (f'[{e["crps_gap"][0]:+.3f}, {e["crps_gap"][1]:+.3f}]' if 'crps_gap' in e else '')
                        mg = (f'[{e["msss_gap"][0]:+.3f}, {e["msss_gap"][1]:+.3f}]' if 'msss_gap' in e else '')
                        log(f'+{h:<4} {name:<10} {msss:+.2f}  {auc or 0:.2f}  {crpss:+.2f}  {cov:.2f}  |  {gap:<30} {mg}')

        # ---- SPEI by season of the target month
        res['spei_season'] = {}
        for k in scales:
            log(f'\nSPEI-{k} by season of the target month   (MSSS / CRPSS;  CRPS gap vs scenarios, 90% CI, < 0 = better)')
            log('lead  season  method      MSSS   CRPSS  |  CRPS gap')
            for h in SEASON_LEADS:
                s = store[(k, h)]
                if h not in leads or not s['scenarios']['o']:
                    continue
                cat = {m: {a: np.concatenate(v) for a, v in s[m].items()} for m in METHODS}
                for sn in ('wet', 'dry'):
                    sel = np.isin(cat['scenarios']['mo'], WET) == (sn == 'wet')
                    if sel.sum() < 30:
                        continue
                    for name in METHODS:
                        c = {a: v[sel] for a, v in cat[name].items()}
                        o = c['o']
                        e = {'msss': float(1 - np.mean((o - c['med']) ** 2) / np.mean(o ** 2)),
                             'crpss': float(1 - c['crps'].mean() / crps_norm01(o).mean()), 'n': int(len(o))}
                        gap = ''
                        if name != 'scenarios':
                            e['crps_gap'] = _boot_gap(c['crps'], cat['scenarios']['crps'][sel], c['yr'], rng)
                            gap = f'[{e["crps_gap"][0]:+.3f}, {e["crps_gap"][1]:+.3f}]'
                        res['spei_season'][f'{k}_{h}_{sn}_{name}'] = e
                        log(f'+{h:<4} {sn:<6}  {name:<10} {e["msss"]:+.2f}  {e["crpss"]:+.2f}  |  {gap}')

        Path(opts['out']).write_text(json.dumps(res, indent=1), encoding='utf-8')
        log(f'\nwrote {opts["out"]}  ({time.time() - t0:.0f}s)')
