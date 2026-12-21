"""Drought risk for the Ichkeul basin, read from the published grid forecast.

This is the single source of the drought risk shown on the analysis page and
the Forecast (SPEI outlook) page, so the two can never disagree:

* forecast   the scenario ensemble published by `build_drought_grid`
             (prediction_engine/drought_grid.py): basin area-weighted median
             SPEI, 10-90 % range and drought chance (SPEI <= -1) per lead.
* score      assistant_brain._score_from_spei(SPEI), the project's 0-100 scale.
* level      the grid's own SPEI class (drought_grid._class) collapsed to the
             five project levels, so the word always matches the map colour.
* drivers    the companion ridge model's exact additive attribution, averaged
             over the 29 cells with the same area weights as the basin value.

One index and one lead are the headline (`headline_view`); the outlook map
opens on that same view so both pages show the same number first.
"""
from __future__ import annotations

from datetime import date

from django.utils import timezone
from django.utils.translation import gettext_lazy as _

# SPEI-3: the agricultural index (root-zone water for rainfed crops), the one
# a farmer acts on and the one the analysis page always reported.
HEADLINE_SCALE = '3'
# CHIRPS final rain arrives 3-6 weeks after month end, so the issue month is
# normally 1-2 months behind today. Beyond this the run is out of date.
STALE_AFTER_MONTHS = 3

LEVELS = ('Normal', 'Mild', 'Moderate', 'Severe', 'Extreme')
_CLASS_LEVEL = {'extreme': 'Extreme', 'severe': 'Severe', 'moderate': 'Moderate', 'mild': 'Mild'}
_LEVEL_BAND = {'Normal': 'low', 'Mild': 'moderate', 'Moderate': 'moderate',
               'Severe': 'high', 'Extreme': 'high'}
LEVEL_LABELS = {'Normal': _('Normal'), 'Mild': _('Mild'), 'Moderate': _('Moderate'),
                'Severe': _('Severe'), 'Extreme': _('Extreme')}
CLASS_LABELS = {
    'extreme': _('Extreme drought'), 'severe': _('Severe drought'), 'moderate': _('Moderate drought'),
    'mild': _('Mild dryness'), 'normal': _('Near normal'), 'wet': _('Moderately wet'),
    'very_wet': _('Very wet'),
}
ADVICE = {
    'Normal': _('No drought expected. Keep the usual irrigation schedule and check soil moisture weekly.'),
    'Mild': _('Slightly dry. Avoid unnecessary irrigation and watch the next update.'),
    'Moderate': _('Drought likely. Shorten the irrigation interval a little and protect the most '
                  'sensitive growth stage first.'),
    'Severe': _('Severe drought expected. Ration water: irrigate priority crops at their critical '
                'stage, delay new sowings and prepare reserve water.'),
    'Extreme': _('Extreme drought expected. Save water for survival irrigation of perennial and '
                 'food crops; do not start new rainfed sowings.'),
}


def spei_class(spei):
    """The grid map's SPEI class (identical to drought_grid._class)."""
    from ..prediction_engine.drought_grid import _class
    return _class(spei)


def assess(spei):
    """Score, level, band and class for one SPEI value, on the project scale."""
    from .assistant_brain import _score_from_spei
    if spei is None:
        return {'spei': None, 'score': None, 'level': None, 'level_label': '', 'band': 'unknown',
                'class': None, 'class_label': ''}
    cls = spei_class(spei)
    level = _CLASS_LEVEL.get(cls, 'Normal')
    return {
        'spei': round(float(spei), 2),
        'score': int(_score_from_spei(float(spei))),
        'level': level,
        'level_label': str(LEVEL_LABELS[level]),
        'band': _LEVEL_BAND[level],
        'class': cls,
        'class_label': str(CLASS_LABELS[cls]),
    }


def _months_between(a: date, b: date):
    return (b.year - a.year) * 12 + b.month - a.month


def _iso(d):
    return date.fromisoformat(str(d)[:10])


def _skill(payload, k, h):
    return (payload.get('skill') or {}).get(f'{k}_{h}') or {}


def headline_view(payload, today=None):
    """(scale, lead) to show first: the current calendar month if that lead is
    verified-skilful, else the first lead (or the observed month, lead 0, when
    no lead is skilful). The outlook map uses this same choice."""
    today = today or timezone.localdate()
    k = HEADLINE_SCALE if HEADLINE_SCALE in (payload.get('scales') or {}) else next(iter(payload.get('scales') or {'3': 0}))
    leads = [int(h) for h in payload.get('leads') or []]
    skilful = [h for h in leads if _skill(payload, k, h).get('skilful')]
    targets = payload.get('target_months') or {}
    current = next((h for h in leads if str(targets.get(str(h), ''))[:7] == today.strftime('%Y-%m')), None)
    if current is not None and current in skilful:
        return k, current
    return k, (1 if 1 in skilful else (min(skilful) if skilful else 0))


def basin_drivers(payload, k, h):
    """Area-weighted mean of the per-cell ridge attributions for (k, h), largest first."""
    sums, labels, total = {}, {}, 0.0
    for cell in (payload.get('cells') or {}).values():
        f = ((cell.get('forecast') or {}).get(str(k)) or {}).get(str(h))
        if not f or not f.get('drivers'):
            continue
        w = float(cell.get('km2') or 1.0)
        total += w
        for d in f['drivers']:
            sums[d['key']] = sums.get(d['key'], 0.0) + w * float(d['effect'])
            labels[d['key']] = d.get('label') or d['key']
    if not total:
        return []
    out = [{'key': key, 'label': labels[key], 'effect': round(v / total, 2)} for key, v in sums.items()]
    return sorted(out, key=lambda d: -abs(d['effect']))


def _lead(payload, k, h):
    b = ((payload.get('basin') or {}).get(str(k)) or {}).get(str(h))
    if not b:
        return None
    sc = (((payload.get('scenarios') or {}).get('basin') or {}).get(str(k)) or {}).get(str(h)) or {}
    sk = _skill(payload, k, h)
    row = {
        'lead': int(h),
        'target_month': str(b.get('target_month') or (payload.get('target_months') or {}).get(str(h)) or '')[:10],
        **assess(b.get('spei')),
        'p10': sc.get('p10'), 'p90': sc.get('p90'),
        # Risk at the dry (p10) and wet (p90) ends of the 80 % range.
        'score_dry': assess(sc.get('p10'))['score'], 'score_wet': assess(sc.get('p90'))['score'],
        'p_drought': b.get('p_drought'),
        'skilful': bool(sk.get('skilful')),
        'auc': sk.get('auc'),
        'rain_needed_mm': sc.get('rain_needed_mm'),
        'rain_needed_pct': sc.get('rain_needed_pct'),
        'rain_normal_mm': sc.get('rain_normal_mm'),
        'driest_year': sc.get('driest_year'),
        'wettest_year': sc.get('wettest_year'),
        'ridge_spei': (b.get('ridge') or {}).get('spei'),
    }
    return row


def summary(run=None, today=None):
    """Everything the analysis page needs about drought risk, from one grid run.

    `run` is a DroughtGridForecast (the latest one when omitted). Returns
    {'available': False, ...} when no forecast has been built yet.
    """
    from ..models import DroughtGridForecast
    today = today or timezone.localdate()
    run = run or DroughtGridForecast.objects.first()
    if run is None:
        return {'available': False,
                'message': str(_('No drought forecast has been built yet. Run: python manage.py build_drought_grid'))}
    p = run.payload or {}
    issue = _iso(p.get('issue_month') or run.issue_month)
    k, h = headline_view(p, today)
    scale = (p.get('scales') or {}).get(k) or {'label': f'SPEI-{k}'}

    history = (p.get('history') or {}).get(k) or []
    observed = None
    if history:
        last = history[-1]
        observed = {'month': str(last['month'])[:7], **assess(last.get('spei'))}

    leads = [r for r in (_lead(p, k, x) for x in (p.get('leads') or [])) if r]
    headline = next((r for r in leads if r['lead'] == h), None)
    if headline is None:
        # Nothing skilful at this scale: the honest current value is the observed one.
        headline = {'lead': 0, 'target_month': issue.isoformat(), **(observed or assess(None)),
                    'p10': None, 'p90': None, 'p_drought': None, 'skilful': True, 'auc': None}
    months_behind = _months_between(issue, today)
    out = {
        'available': True,
        'area': 'Ichkeul basin',
        'n_cells': len(p.get('cells') or {}),
        'scale': k,
        'scale_label': scale.get('label', f'SPEI-{k}'),
        'scale_meaning': scale.get('meaning', ''),
        'issue_month': issue.isoformat(),
        # The newest month(s) use ERA5-Land rain scaled to CHIRPS until CHIRPS publishes them.
        'provisional': issue.strftime('%Y-%m') in ((p.get('provisional') or {}).get('months') or []),
        'generated_at': run.generated_at.isoformat() if getattr(run, 'generated_at', None) else None,
        'model_version': p.get('model_version') or run.model_version,
        'months_behind': months_behind,
        'stale': months_behind > STALE_AFTER_MONTHS,
        'headline': headline,
        'is_current_month': headline['target_month'][:7] == today.strftime('%Y-%m'),
        'recommendation': str(ADVICE[headline['level']]) if headline.get('level') else '',
        'observed': observed,
        'leads': leads,
        'history': [{'month': str(x['month'])[:7], **assess(x.get('spei'))} for x in history[-12:]],
        'drivers': basin_drivers(p, k, headline['lead']) if headline['lead'] else [],
        'max_skilful_lead': max([r['lead'] for r in leads if r['skilful']] or [0]),
    }
    out['insight'] = insight_text(out)
    return out


def _month_name(iso):
    return date.fromisoformat(str(iso)[:7] + '-01').strftime('%B %Y')


def insight_text(s):
    """One plain sentence built only from the summary (page insight and PDF)."""
    if not s.get('available'):
        return s.get('message', '')
    h = s['headline']
    parts = []
    if h.get('spei') is not None:
        what = (_('Forecast for %(month)s') if h['lead'] else _('Observed in %(month)s')) % {
            'month': _month_name(h['target_month'])}
        parts.append(_('%(what)s: %(scale)s %(spei)+.2f in the Ichkeul basin (%(cls)s), '
                       'drought risk %(level)s (%(score)s/100).') % {
            'what': what, 'scale': s['scale_label'], 'spei': h['spei'], 'cls': h['class_label'],
            'level': h['level_label'].lower(), 'score': h['score']})
    if s.get('provisional'):
        parts.append(_('The latest month uses a provisional rain estimate (ERA5-Land) until CHIRPS is published.'))
    if h.get('p_drought') is not None:
        parts.append(_('%(p)s%% of past-weather scenarios end in drought (SPEI ≤ −1).') % {
            'p': round(100 * h['p_drought'])})
    if s.get('drivers'):
        d = s['drivers'][0]
        parts.append(_('Main driver: %(label)s (%(effect)+.2f SPEI, %(dir)s).') % {
            'label': str(d['label']).lower(), 'effect': d['effect'],
            'dir': _('drier') if d['effect'] < 0 else _('wetter')})
    return ' '.join(str(p) for p in parts)


def cell_headline(payload, lat, lon, k, h):
    """Forecast of the grid cell whose centre is nearest to (lat, lon)."""
    cells = payload.get('cells') or {}
    if not cells or lat is None or lon is None:
        return None
    cid, cell = min(cells.items(), key=lambda kv: (kv[1]['lat'] - lat) ** 2 + (kv[1]['lon'] - lon) ** 2)
    if (cell['lat'] - lat) ** 2 + (cell['lon'] - lon) ** 2 > 0.15 ** 2:
        return None          # outside the basin grid
    if h:
        f = ((cell.get('forecast') or {}).get(str(k)) or {}).get(str(h)) or {}
        spei = f.get('spei')
    else:
        spei = (cell.get('observed') or {}).get(f'spei{k}')
    return {'cell': cid, **assess(spei)}


def outlook_extras(payload, today=None):
    """Additions to the /api/drought-grid/ payload so the outlook map uses the
    same headline view, scores and basin drivers as the analysis page."""
    k, h = headline_view(payload, today)
    keep = ('score', 'level', 'level_label', 'band')
    scores, drivers = {}, {}
    for sk, by_lead in (payload.get('basin') or {}).items():
        for lead, b in by_lead.items():
            a = assess(b.get('spei'))
            scores.setdefault(sk, {})[lead] = {key: a[key] for key in keep}
            drivers.setdefault(sk, {})[lead] = basin_drivers(payload, sk, lead)
    for sk, hist in (payload.get('history') or {}).items():
        if hist:      # lead 0 = the last observed month, as on the map
            a = assess(hist[-1].get('spei'))
            scores.setdefault(sk, {})['0'] = {key: a[key] for key in keep}
    return {'headline': {'scale': k, 'lead': h}, 'basin_scores': scores, 'basin_drivers': drivers}
