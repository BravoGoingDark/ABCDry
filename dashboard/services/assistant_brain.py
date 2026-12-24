"""Grounded, generative brain for the AgroAI assistant.

Design (scientific integrity first):

  1. FACTS    deterministic SQL aggregation over the project tables
              (climate, SPEI/drought indices, forecasts, remote sensing).
  2. RULES    deterministic drought + agronomy decisions. The LLM never
              decides risk, level, score or the recommended action.
  3. LLM      a local Ollama model that only *explains* the facts in the
              user's language. Its output is validated against the facts
              before it is returned.
  4. FALLBACK trilingual template built from the same facts, used when the
              LLM is unavailable, too slow, or produces unverifiable numbers.

Nothing here invents data: if a value is missing it is reported as
"not available" instead of being defaulted to a reassuring number.
"""
import json
import logging
import re

import requests
from django.conf import settings
from django.core.cache import cache
from django.db.models import Avg

from dashboard.models import Region, RemoteSensingMetrics
from dashboard.services import assistant_nlu as nlu
from dashboard.services.crop_kb import CROP_KB, LOW_WATER_CROPS

logger = logging.getLogger(__name__)

ENGINE_VERSION = 'rag3'         # bump to invalidate every cached answer
LLM_CACHE_TTL = 60 * 60 * 6     # 6 h  (facts change, so keep it short)
TPL_CACHE_TTL = 60 * 60 * 24 * 20   # 20 days for deterministic templates
MODEL_CACHE_KEY = 'assistant:llm_model'
MODEL_CACHE_TTL = 60 * 5

# Preferred small models, best first (matches the models actually shipped
# with the project's local Ollama install).
MODEL_PREFERENCE = ('gemma3:4b', 'gemma3:1b', 'qwen2.5:3b', 'phi4-mini',
                    'llama3.2:3b', 'llama3.1:8b')

LANGUAGES = {'en': 'English', 'fr': 'French', 'ar': 'Arabic'}
MONTH_NAMES = {1: 'January', 2: 'February', 3: 'March', 4: 'April', 5: 'May',
               6: 'June', 7: 'July', 8: 'August', 9: 'September',
               10: 'October', 11: 'November', 12: 'December'}


def detect_language(text):
    """Detect whether user query is in Arabic, French, or English.

    The text is folded first (case, accents, Arabic marks), so "Sécheresse"
    and "سَقَاء" are recognised like their plain spellings.
    """
    if not text:
        return None
    if re.search(r'[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF]', text):
        return 'ar'
    tokens = set(nlu.tokenize(text))
    fr_markers = {
        'je', 'tu', 'il', 'elle', 'on', 'nous', 'vous', 'ils', 'elles',
        'le', 'la', 'les', 'un', 'une', 'des', 'du', 'de', 'dans', 'en',
        'est', 'sont', 'suis', 'es', 'avez', 'avons', 'ont',
        'qui', 'que', 'quoi', 'quand', 'comment', 'pourquoi', 'ou', 'ou',
        'dois', 'peut', 'faire', 'arroser', 'irriguer', 'pluie', 'secheresse',
        'ble', 'tomate', 'olivier', 'merci', 'bonjour', 'salut'
    }
    en_markers = {
        'i', 'you', 'he', 'she', 'it', 'we', 'they',
        'the', 'a', 'an', 'is', 'are', 'am', 'was', 'were', 'have', 'has',
        'in', 'on', 'at', 'to', 'for', 'of', 'with', 'from',
        'who', 'what', 'when', 'where', 'why', 'how', 'which',
        'should', 'can', 'will', 'would', 'do', 'does', 'did',
        'water', 'irrigate', 'rain', 'drought', 'wheat', 'tomato', 'olive',
        'thanks', 'hello', 'hi'
    }
    fr_hits = len(tokens & fr_markers)
    en_hits = len(tokens & en_markers)
    if fr_hits > en_hits:
        return 'fr'
    if en_hits > fr_hits:
        return 'en'
    return None


# --------------------------------------------------------------------------- #
# LLM configuration + model resolution
# --------------------------------------------------------------------------- #
def llm_config():
    """Assistant LLM settings, read from Django settings / environment."""
    return {
        'url': getattr(settings, 'ASSISTANT_LLM_URL', 'http://127.0.0.1:11434'),
        'model': getattr(settings, 'ASSISTANT_LLM_MODEL', '') or '',
        'timeout': int(getattr(settings, 'ASSISTANT_LLM_TIMEOUT', 60)),
        'keep_alive': getattr(settings, 'ASSISTANT_LLM_KEEP_ALIVE', '30m'),
        'num_ctx': int(getattr(settings, 'ASSISTANT_LLM_NUM_CTX', 4096)),
        'temperature': float(getattr(settings, 'ASSISTANT_LLM_TEMPERATURE', 0.2)),
        'enabled': bool(getattr(settings, 'ASSISTANT_LLM_ENABLED', True)),
        # OpenAI-compatible hosted model (first choice when configured)
        'provider': getattr(settings, 'ASSISTANT_LLM_PROVIDER', 'ollama') or 'ollama',
        'api_url': (getattr(settings, 'ASSISTANT_API_URL', '') or '').rstrip('/'),
        'api_key': getattr(settings, 'ASSISTANT_API_KEY', '') or '',
        'api_model': getattr(settings, 'ASSISTANT_API_MODEL', '') or '',
        'api_timeout': int(getattr(settings, 'ASSISTANT_API_TIMEOUT', 20)),
    }


def api_configured(cfg=None):
    cfg = cfg or llm_config()
    return (cfg['provider'] == 'openai' and bool(cfg['api_url'])
            and bool(cfg['api_key']) and bool(cfg['api_model']))


def _chat_api(messages, cfg, max_tokens):
    """One call to an OpenAI-compatible chat API; text or None."""
    try:
        resp = requests.post(
            f"{cfg['api_url']}/chat/completions",
            headers={'Authorization': f"Bearer {cfg['api_key']}", 'Content-Type': 'application/json'},
            json={'model': cfg['api_model'], 'messages': messages,
                  'temperature': cfg['temperature'], 'max_tokens': max_tokens},
            timeout=cfg['api_timeout'])
        if resp.status_code != 200:
            logger.warning('assistant: API returned HTTP %s (%s)', resp.status_code, resp.text[:200])
            return None
        choices = resp.json().get('choices') or []
        text = ((choices[0].get('message') or {}).get('content') or '').strip() if choices else ''
        return text or None
    except Exception as exc:                       # noqa: BLE001
        logger.warning('assistant: API call failed (%s: %s)', type(exc).__name__, exc)
        return None


def _chat_ollama(messages, cfg, model, max_tokens):
    """One call to the local Ollama model; text or None."""
    try:
        resp = requests.post(
            f"{cfg['url']}/api/chat",
            json={'model': model, 'messages': messages, 'stream': False,
                  'keep_alive': cfg['keep_alive'],
                  'options': {'temperature': cfg['temperature'],
                              'num_ctx': cfg['num_ctx'],
                              'num_predict': max_tokens}},
            timeout=cfg['timeout'])
        if resp.status_code != 200:
            logger.warning('assistant: Ollama returned HTTP %s for model %s', resp.status_code, model)
            return None
        return ((resp.json().get('message') or {}).get('content') or '').strip() or None
    except Exception as exc:                       # noqa: BLE001
        logger.warning('assistant: LLM call failed with model %s (%s: %s)',
                       model, type(exc).__name__, exc)
        return None


def chat_completion(messages, max_tokens=220):
    """Hosted API first (when configured), then the local model.

    Returns (text_or_None, model_label). Every failure falls through, and
    None lets the caller answer from the deterministic template.
    """
    cfg = llm_config()
    if not cfg['enabled']:
        return None, ''
    if api_configured(cfg):
        text = _chat_api(messages, cfg, max_tokens)
        if text:
            return text, 'api:' + cfg['api_model']
    model = resolve_local_model()
    if model:
        text = _chat_ollama(messages, cfg, model, max_tokens)
        if text:
            return text, model
    return None, ''


def installed_models(url=None):
    """Names of the models the local Ollama server actually has."""
    url = url or llm_config()['url']
    try:
        resp = requests.get(f'{url}/api/tags', timeout=5)
        if resp.status_code == 200:
            return [m.get('name') for m in resp.json().get('models', []) if m.get('name')]
    except Exception as exc:              # noqa: BLE001 - never break an answer
        logger.warning('assistant: Ollama unreachable at %s (%s)', url, exc)
    return []


def resolve_model(force=False):
    """Label of the model that will answer: the hosted API when configured,
    else the local one; '' when none (template answers only)."""
    cfg = llm_config()
    if cfg['enabled'] and api_configured(cfg):
        return 'api:' + cfg['api_model']
    return resolve_local_model(force)


def resolve_local_model(force=False):
    """Configured model if installed, else the best installed model.

    Returns '' when no model is available (assistant runs template-only).
    The previous implementation silently required 'llama3.2:3b', which was
    never installed, so the LLM was never used at all.
    """
    cfg = llm_config()
    if not cfg['enabled']:
        return ''
    if not force:
        cached = cache.get(MODEL_CACHE_KEY)
        if cached is not None:
            return cached

    available = installed_models(cfg['url'])
    chosen = ''
    if cfg['model']:
        if cfg['model'] in available:
            chosen = cfg['model']
        else:
            logger.warning('assistant: configured model %r is not installed; '
                           'falling back to auto-detect', cfg['model'])
    if not chosen:
        for candidate in MODEL_PREFERENCE:
            if candidate in available:
                chosen = candidate
                break
    if not chosen and available:
        chosen = available[0]
    if not chosen:
        logger.warning('assistant: no Ollama model available - the assistant '
                       'will answer from deterministic templates only')
    cache.set(MODEL_CACHE_KEY, chosen, MODEL_CACHE_TTL)
    return chosen


# --------------------------------------------------------------------------- #
# Numeric grounding: reject LLM text whose numbers are not in the facts
# --------------------------------------------------------------------------- #
_NUMBER_RE = re.compile(r'\d+(?:[.,]\d+)?')


def _collect_numbers(value, out):
    """Recursively collect every numeric value from the facts structure."""
    if isinstance(value, bool) or value is None:
        return
    if isinstance(value, (int, float)):
        out.append(float(value))
    elif isinstance(value, str):
        for token in _NUMBER_RE.findall(value):
            try:
                out.append(float(token.replace(',', '.')))
            except ValueError:
                pass
    elif isinstance(value, dict):
        for item in value.values():
            _collect_numbers(item, out)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _collect_numbers(item, out)


def allowed_numbers(facts, extra=None):
    """Numbers the assistant is permitted to mention.

    `extra` carries values that came from retrieved reference context, which
    the grounding check must accept alongside the database facts.
    """
    raw = []
    _collect_numbers(facts, raw)
    for value in (extra or ()):
        try:
            raw.append(float(value))
        except (TypeError, ValueError):
            continue
    allowed = set()
    for value in raw:
        allowed.add(round(value))
        allowed.add(round(value, 1))
        allowed.add(round(value, 2))
        allowed.add(int(value))
    # calendar-ish constants are always legitimate
    allowed.update(range(0, 13))                     # months, weeks, days
    allowed.update(range(1990, 2101))                # years
    allowed.update({15, 20, 25, 30, 40, 45, 50, 60, 75, 80, 90, 100})
    return allowed


def validate_numbers(text, facts, tolerance=None, extra=None):
    """Return the numbers in `text` that cannot be traced back to `facts`.

    A number is accepted when it matches a fact value, or is within a small
    rounding distance of one (``max(1, 2%)``) so that legitimate rounding by
    the model is not treated as a fabrication. `extra` widens the permitted
    set with values taken from retrieved reference context.
    """
    allowed = allowed_numbers(facts, extra=extra)
    bad = []
    for token in _NUMBER_RE.findall(text or ''):
        try:
            value = float(token.replace(',', '.'))
        except ValueError:
            continue
        if round(value) in allowed or round(value, 1) in allowed:
            continue
        limit = tolerance if tolerance is not None else max(1.0, abs(value) * 0.02)
        if any(abs(value - candidate) <= limit for candidate in allowed):
            continue
        bad.append(token)
    return bad


def _tidy(text):
    """Remove trailing bullet artefacts, leaked prompt tags, and duplicated whitespace."""
    if not text:
        return text
    # Normalize unicode dashes and quotes
    text = text.replace('\u2013', '-').replace('\u2014', '-').replace('\u2018', "'").replace('\u2019', "'")
    # Strip any leaked prompt references or SQL/bash codeblocks
    text = re.sub(r'REFERENCE\s+\d+.*', '', text, flags=re.IGNORECASE)
    text = re.sub(r'psql\s+-U.*', '', text, flags=re.IGNORECASE)
    cleaned = []
    for line in text.splitlines():
        stripped = line.rstrip()
        if stripped.strip() in ('-', '*', '•'):
            continue
        cleaned.append(stripped)
    return re.sub(r'[ \t]{2,}', ' ', '\n'.join(cleaned)).strip()


# --------------------------------------------------------------------------- #
# FACTS: deterministic aggregation over the project tables
# --------------------------------------------------------------------------- #
def _f(value):
    """Decimal/None -> float/None."""
    return None if value is None else float(value)


def _round(value, digits=1):
    return None if value is None else round(float(value), digits)


def _resolve_region(region_id):
    """Explicit region, else Ichkeul, else the region with the most climate data."""
    if region_id:
        region = Region.objects.filter(id=region_id).first()
        if region:
            return region
    region = Region.objects.filter(name__iexact='Ichkeul').first()
    if region:
        return region
    return Region.objects.first()


def _total(rows, key):
    values = [float(r[key]) for r in rows if r.get(key) is not None]
    return round(sum(values), 1) if values else None


def _mean(rows, key, digits=1):
    values = [float(r[key]) for r in rows if r.get(key) is not None]
    return round(sum(values) / len(values), digits) if values else None


def _extreme(rows, key, biggest=True):
    values = [float(r[key]) for r in rows if r.get(key) is not None]
    if not values:
        return None
    return round(max(values) if biggest else min(values), 1)


def _daily_rs(region, start=None, end=None):
    """Per-date remote-sensing aggregates for a region."""
    qs = RemoteSensingMetrics.objects.filter(region=region)
    if start is not None:
        qs = qs.filter(measurement_date__gte=start)
    if end is not None:
        qs = qs.filter(measurement_date__lte=end)
    return list(qs.values('measurement_date').annotate(
        ndvi=Avg('ndvi'), ndwi=Avg('ndwi'),
        lst=Avg('land_surface_temperature_c'),
        soil=Avg('satellite_soil_moisture_percent'),
        vci=Avg('vegetation_condition_index'),
        sebal=Avg('evapotranspiration_sebal_mmday'),
    ).order_by('measurement_date'))


def _trend(rows, key):
    """Change between the first and last available value of a series."""
    values = [float(r[key]) for r in rows if r.get(key) is not None]
    if len(values) < 2:
        return None
    return round(values[-1] - values[0], 3)


def _season(month):
    return {12: 'winter', 1: 'winter', 2: 'winter',
            3: 'spring', 4: 'spring', 5: 'spring',
            6: 'summer', 7: 'summer', 8: 'summer'}.get(month, 'autumn')


def _score_from_spei(spei):
    """Deterministic SPEI-3 -> 0-100 risk score (documented convention)."""
    if spei is None:
        return None
    if spei >= 0:
        return 10
    if spei >= -0.5:
        return round(10 + (-spei / 0.5) * 10)
    if spei >= -1.0:
        return round(20 + ((-spei - 0.5) / 0.5) * 20)
    if spei >= -1.5:
        return round(40 + ((-spei - 1.0) / 0.5) * 20)
    if spei >= -2.0:
        return round(60 + ((-spei - 1.5) / 0.5) * 20)
    return min(100, round(80 + ((-spei - 2.0) / 1.0) * 20))


def _requested_period(question):
    """Detect 'July 2019' / '2019-07' style periods in the question."""
    text = (question or '').lower()
    month = None
    for number, name in MONTH_NAMES.items():
        if name.lower() in text:
            month = number
            break
    if month is None:
        match = re.search(r'\b(20\d{2})[-/](\d{1,2})\b', text)
        if match:
            month = int(match.group(2))
    years = [int(y) for y in re.findall(r'\b(19\d{2}|20\d{2})\b', text)]
    year = years[-1] if years else None
    if month and not 1 <= month <= 12:
        month = None
    return year, month


def _spei_level(spei):
    if spei is None:
        return 'unknown'
    if spei > -0.5:
        return 'Normal'
    if spei > -1.0:
        return 'Mild'
    if spei > -1.5:
        return 'Moderate'
    if spei > -2.0:
        return 'Severe'
    return 'Extreme'


# Forecast rows sometimes store a level string (Low/Moderate/High/...) and
# sometimes leave it empty; map both conventions onto one vocabulary.
LEVEL_ALIASES = {'low': 'Normal', 'normal': 'Normal', 'mild': 'Mild',
                 'moderate': 'Moderate', 'medium': 'Moderate',
                 'high': 'Severe', 'severe': 'Severe', 'extreme': 'Extreme',
                 'very high': 'Extreme', '': None, None: None}


def _level_from_score(score):
    """Documented score -> level convention (0-100)."""
    if score is None:
        return None
    if score <= 20:
        return 'Normal'
    if score <= 40:
        return 'Mild'
    if score <= 60:
        return 'Moderate'
    if score <= 80:
        return 'Severe'
    return 'Extreme'


def _normalise_level(raw_level, score=None):
    """Level from the database, falling back to the score, else SPEI."""
    if raw_level is not None:
        mapped = LEVEL_ALIASES.get(str(raw_level).strip().lower(), None)
        if mapped:
            return mapped
    return _level_from_score(score)



def build_facts(region_id=None, crop=None, question=''):
    """Everything the assistant is allowed to talk about, from the database."""
    from datetime import timedelta

    region = _resolve_region(region_id)
    if region is None:
        return {'region': 'unknown', 'data_available': False,
                'data_warnings': ['no region is configured in the system']}

    # Climate comes from the basin grid (CHIRPS rain + ERA5-Land, monthly since
    # 1981, services/basin_climate): the "30d" keys hold the last complete
    # month, "90d" the last 3 months, and so on.
    from .basin_climate import basin_monthly, covers
    from . import grid_risk
    monthly = basin_monthly() if covers(region) else None
    if monthly is not None and not monthly.empty:
        monthly = monthly.dropna(subset=['P'])
    last = monthly.index[-1] if monthly is not None and len(monthly) else None
    last_date = last.to_timestamp(how='end').date() if last is not None else None

    facts = {
        'region': region.name,
        'country': region.country,
        'region_latitude': _f(region.latitude),
        'region_longitude': _f(region.longitude),
        'elevation_m': region.elevation_m,
        'area_km2': _f(region.area_km2),
        'climate_source': 'CHIRPS rain + ERA5-Land, 29-cell basin grid, monthly',
        'data_available': bool(last_date),
        'measured_until': last_date,
        'measured_from': monthly.index[0].to_timestamp().date() if last is not None else None,
        'climate_months': int(len(monthly)) if last is not None else 0,
        'crop': crop,
        'month': MONTH_NAMES.get(last_date.month) if last_date else None,
        'season': _season(last_date.month) if last_date else None,
    }
    warnings = []
    if not last_date:
        warnings.append('no climate data exist for this region (the basin grid covers Ichkeul only)')
        facts['data_warnings'] = warnings
        return facts

    def _sum(col, n):
        w = monthly[col].iloc[-n:]
        return round(float(w.sum()), 1) if len(w) == n and w.notna().all() else None

    def _last(col, nd=1):
        v = monthly[col].iloc[-1]
        return round(float(v), nd) if v == v else None

    climate = {'period_last_month': str(last)}
    for label, n in {'30d': 1, '90d': 3, '180d': 6, '365d': 12}.items():
        climate[f'rain_{label}_mm'] = _sum('P', n)
        climate[f'et0_{label}_mm'] = _sum('PET', n)
    climate.update({'tmean_30d_c': _last('T'), 'tmax_30d_c': _last('Tmax'),
                    'tmin_30d_c': _last('Tmin')})
    if climate['rain_30d_mm'] is not None and climate['et0_30d_mm'] is not None:
        climate['water_balance_30d_mm'] = round(climate['rain_30d_mm'] - climate['et0_30d_mm'], 1)
    if monthly['provisional'].iloc[-1]:
        warnings.append(f'rain for {last} is provisional (ERA5-Land scaled to CHIRPS)')

    # ── climatology for the last month's calendar month (all earlier years) ─
    same = monthly[(monthly.index.month == last.month) & (monthly.index.year < last.year)]['P']
    if len(same):
        clim_mean = round(float(same.mean()), 1)
        this_month = _last('P')
        climate['rain_this_month_mm'] = this_month
        climate['rain_month_climatology_mm'] = clim_mean
        climate['rain_month_years_used'] = int(len(same))
        if clim_mean > 0 and this_month is not None:
            climate['rain_month_deficit_pct'] = round(100 * (this_month - clim_mean) / clim_mean)

    # ── explicitly requested period (e.g. "rainfall July 2019") ─────────
    year, month = _requested_period(question)
    if month:
        req = monthly[(monthly.index.month == month)
                      & ((monthly.index.year == year) if year else True)]
        if len(req):
            facts['requested_period'] = {
                'month': MONTH_NAMES.get(month),
                'year': year,
                'rain_mm': round(float(req['P'].mean() if year is None else req['P'].sum()), 1),
                'et0_mm': round(float(req['PET'].mean() if year is None else req['PET'].sum()), 1),
                'tmean_c': round(float(req['T'].mean()), 1),
                'months': int(len(req)),
                'note': 'mean over all years' if year is None else None,
            }
        else:
            warnings.append(f'no data are stored for {MONTH_NAMES.get(month)}'
                            + (f' {year}' if year else ''))

    facts['climate'] = climate

    # ── drought index and forecast: the published grid run ──────────────
    from ..models import DroughtGridForecast
    run = DroughtGridForecast.objects.first()
    payload = (run.payload or {}) if run else {}
    hist3 = (payload.get('history') or {}).get('3') or []
    hist12 = (payload.get('history') or {}).get('12') or []
    if hist3:
        facts['drought'] = {
            'as_of': str(hist3[-1]['month'])[:7],
            'spei_3month': _f(hist3[-1].get('spei')),
            'spei_12month': _f(hist12[-1].get('spei')) if hist12 else None,
            'severity_class': grid_risk.assess(hist3[-1].get('spei'))['class'],
        }
        if len(hist3) > 3 and hist3[-4].get('spei') is not None and hist3[-1].get('spei') is not None:
            facts['drought']['spei_3month_change_3m'] = round(
                float(hist3[-1]['spei']) - float(hist3[-4]['spei']), 2)
    else:
        warnings.append('no SPEI has been computed yet (run build_drought_grid)')

    lead1 = grid_risk._lead(payload, '3', 1) if payload else None
    if lead1 and lead1.get('skilful'):
        def _row(r):
            return {'target_month': r['target_month'], 'spei': r.get('spei'),
                    'risk_score': r.get('score'), 'level': r.get('level'),
                    'spei_range_80pct': [r.get('p10'), r.get('p90')],
                    'probability_drought_pct': (round(100 * r['p_drought'])
                                                if r.get('p_drought') is not None else None)}
        facts['forecast'] = {
            'model_version': payload.get('model_version'),
            'method': 'scenario ensemble of past weather years (SPEI-3), with ridge driver attribution',
            'issue_month': payload.get('issue_month'),
            'next_month': _row(lead1),
            'top_drivers': grid_risk.basin_drivers(payload, '3', 1)[:4],
        }
        lead2 = grid_risk._lead(payload, '3', 2)
        if lead2 and lead2.get('skilful'):
            facts['forecast']['two_month'] = _row(lead2)
        warnings.append('SPEI-3 has verified forecast skill only 1-2 months ahead')
    else:
        warnings.append('no skilful SPEI forecast is published for this region')

    # ── remote sensing ──────────────────────────────────────────────────
    rs_all = _daily_rs(region)
    if rs_all:
        rs90 = _daily_rs(region, start=last_date - timedelta(days=89), end=last_date)
        facts['remote_sensing'] = {
            'as_of': rs_all[-1]['measurement_date'],
            'ndvi': _round(rs_all[-1]['ndvi'], 3),
            'ndwi': _round(rs_all[-1]['ndwi'], 3),
            'vegetation_condition_index': _round(rs_all[-1]['vci'], 1),
            'land_surface_temperature_c': _round(rs_all[-1]['lst'], 1),
            'soil_moisture_pct': _round(rs_all[-1]['soil'], 1),
            'evapotranspiration_sebal_mmday': _round(rs_all[-1]['sebal'], 2),
            'ndvi_trend_90d': _trend(rs90, 'ndvi'),
            'soil_moisture_trend_90d': _trend(rs90, 'soil'),
        }
    else:
        warnings.append('no satellite (remote sensing) rows exist for this region')

    # ── crop knowledge ──────────────────────────────────────────────────
    if crop and crop in CROP_KB:
        info = CROP_KB[crop]
        facts['crop_profile'] = {
            'name': crop,
            'water_need': info.get('water_need'),
            'planting_months': info.get('planting_months'),
            'critical_stages': (info.get('critical_stages') or {}).get('en'),
            'in_planting_window_now': last_date.month in (info.get('planting_months') or []),
        }
    if crop is None:
        facts['low_water_crop_options'] = list(LOW_WATER_CROPS)[:6]

    # ── deterministic risk statement (never the LLM's job) ──────────────
    next_month = (facts.get('forecast') or {}).get('next_month') or {}
    three_month = (facts.get('forecast') or {}).get('three_month') or {}
    spei3 = (facts.get('drought') or {}).get('spei_3month')
    # Use the stored level when present, else derive it from the score so the
    # answer never says "unknown" while a score exists.
    if next_month.get('risk_score') is not None:
        next_month['level'] = _normalise_level(next_month.get('level'),
                                               next_month.get('risk_score'))
    if three_month.get('risk_score') is not None:
        three_month['level'] = _normalise_level(three_month.get('level'),
                                                three_month.get('risk_score'))
    if next_month.get('risk_score') is not None:
        summary = {'risk_score': next_month['risk_score'],
                   'risk_level': next_month.get('level'),
                   'risk_source': 'grid scenario forecast (SPEI-3, next month)'}
    elif spei3 is not None:
        summary = {'risk_score': _score_from_spei(spei3),
                   'risk_level': _spei_level(spei3),
                   'risk_source': 'observed SPEI-3 (no forecast available)'}
    else:
        summary = {'risk_score': None, 'risk_level': 'unknown',
                   'risk_source': 'insufficient data'}
        warnings.append('SPEI-3 is missing, so no reliable drought level can be stated')
    if next_month.get('probability_drought_pct') is not None:
        prob = next_month['probability_drought_pct']
        summary['probability_drought_next_month_pct'] = prob
        # Deterministic yes/no verdict: 24% must NOT be reported as "drought
        # expected" (a local model got that wrong when left to decide).
        summary['next_month_verdict'] = (
            'likely' if prob >= 60 else 'possible' if prob >= 30 else 'unlikely')
    facts['summary'] = summary

    if climate.get('et0_30d_mm') is not None and climate['et0_30d_mm'] < 15:
        warnings.append('the stored ET0 values look implausibly low for this '
                        'region; the SPEI may be affected - verify the import')
    facts['data_warnings'] = warnings
    return facts


# --------------------------------------------------------------------------- #
# INTENT: what is the user actually asking?
# --------------------------------------------------------------------------- #
# The keyword table lives in the NLU layer, which owns normalisation and
# fuzzy matching; it is re-exported here for existing importers.
INTENT_KEYWORDS = nlu.INTENT_KEYWORDS


def classify_intent(question):
    """Keyword intent classifier with a real `freeform` fallback.

    The old version silently mapped every unrecognised question to
    'drought_status', so "who are you?" and "my wheat is yellow" both got the
    same drought paragraph. Matching now runs through the NLU layer, which
    folds accents and Arabic marks and tolerates typos, while still anchoring
    on a word boundary so "wheat" does not match the keyword "heat".
    """
    return nlu.match_intent(question)[0]


# --------------------------------------------------------------------------- #
# RULES: deterministic decisions (the LLM never sets risk or action)
# --------------------------------------------------------------------------- #
def apply_rules(facts, intent, crop=None):
    """Return the deterministic action code + supporting evidence."""
    summary = facts.get('summary') or {}
    score = summary.get('risk_score')
    level = summary.get('risk_level') or 'unknown'
    bucket = (level or '').lower()
    profile = facts.get('crop_profile') or {}
    water_need = profile.get('water_need')
    rs = facts.get('remote_sensing') or {}
    soil = rs.get('soil_moisture_pct')
    drought = facts.get('drought') or {}
    spei3 = drought.get('spei_3month')

    if score is None:
        action = 'no_data'
    elif intent == 'irrigation':
        if bucket in ('severe', 'extreme'):
            action = 'urgent'
        elif bucket == 'high' or (water_need == 'high' and (soil if soil is not None else 100) < 55):
            action = 'soon'
        elif bucket == 'moderate' or (soil is not None and soil < 40):
            action = 'monitor'
        else:
            action = 'normal'
    elif intent == 'planting':
        if not profile:
            action = ('recommend_low_water' if bucket in ('severe', 'extreme')
                      else 'lean_low_water' if bucket == 'high' else 'normal_choice')
        else:
            in_window = profile.get('in_planting_window_now')
            if bucket in ('severe', 'extreme'):
                action = ('postpone_or_switch'
                          if (not in_window or water_need == 'high') else 'caution')
            elif bucket == 'high':
                action = 'caution'
            else:
                action = 'go' if in_window else 'wait_window'
    elif intent == 'water_reduction':
        action = ('mandatory' if bucket in ('severe', 'extreme')
                  else 'strong' if bucket == 'high'
                  else 'voluntary' if bucket == 'moderate' else 'none')
    elif intent == 'crop_care':
        action = ('stress_watch' if bucket in ('high', 'severe', 'extreme')
                  else 'routine')
    else:
        action = 'inform'

    note = None
    trend = drought.get('spei_3month_change_3m')
    if soil is not None and soil < 25:
        note = 'satellite soil moisture is very low'
    elif rs.get('ndvi_trend_90d') is not None and rs['ndvi_trend_90d'] < -0.05:
        note = 'vegetation greenness declined over the last 90 days'
    elif trend is not None and trend < -0.3:
        note = 'SPEI-3 has been deteriorating over the last three months'

    return {
        'action': action,
        'risk_score': score,
        'risk_level': level,
        'bucket': bucket,
        'spei_3month': spei3,
        'priority_note': note,
        'evidence': [line for line in (
            f'SPEI-3={spei3}' if spei3 is not None else None,
            f'soil_moisture={soil}%' if soil is not None else None,
            f'ndvi={rs.get("ndvi")}' if rs.get('ndvi') is not None else None,
        ) if line],
    }


# --------------------------------------------------------------------------- #
# Trilingual deterministic answers (fallback + always the source of truth)
# --------------------------------------------------------------------------- #
ACTIONS = {
    'urgent': ('Water stress is severe: irrigate critical crops within 2-3 days, '
               'prioritise the highest-value crops and irrigate at dawn or dusk.',
               "Stress hydrique sévère : irriguez les cultures critiques sous 2-3 jours, "
               "priorité aux cultures à plus forte valeur, tôt le matin ou en soirée.",
               'الإجهاد المائي شديد: اسقِ المحاصيل الحساسة خلال 2 إلى 3 أيام، '
               'وأعطِ الأولوية للمحاصيل الأعلى قيمة، مع السقي عند الفجر أو الغروب.'),
    'soon': ('Plan irrigation within 5-7 days for your most valuable crops, '
             'after checking soil moisture.',
             "Prévoyez l'irrigation dans 5 à 7 jours pour vos cultures les plus "
             "précieuses, après contrôle de l'humidité du sol.",
             'خطّط للسقي خلال 5 إلى 7 أيام للمحاصيل الأكثر أهمية، بعد التحقق من رطوبة التربة.'),
    'monitor': ('No immediate irrigation is needed, but check soil moisture twice '
                'a week and be ready to irrigate.',
                "Aucune irrigation immédiate n'est nécessaire, mais contrôlez "
                "l'humidité du sol deux fois par semaine.",
                'لا حاجة لسقي فوري، لكن راقب رطوبة التربة مرتين أسبوعياً وكن مستعداً للسقي.'),
    'normal': ('Keep your usual irrigation schedule and monitor weekly.',
               "Gardez votre calendrier d'irrigation habituel et surveillez chaque semaine.",
               'حافظ على جدول السقي المعتاد وراقب الوضع أسبوعياً.'),
    'postpone_or_switch': ('Postpone sowing or switch to a lower-water crop.',
                           "Reportez le semis ou passez à une culture moins gourmande en eau.",
                           'أجّل البذر أو انتقل إلى محصول أقل استهلاكاً للماء.'),
    'caution': ('Sowing is possible but risky in these conditions: sow only with '
                'assured irrigation and mulching.',
                "Le semis reste possible mais risqué : semez uniquement avec une "
                "irrigation assurée et un paillage.",
                'الزراعة ممكنة لكنها محفوفة بالمخاطر: ازرع فقط مع ضمان الري والتغطية بالنشارة.'),
    'go': ('Conditions allow sowing this month; follow the usual density and '
           'irrigate at emergence.',
           "Les conditions permettent le semis ce mois-ci ; respectez la densité "
           "habituelle et irriguez à la levée.",
           'الظروف مناسبة للزراعة هذا الشهر؛ التزم بالكثافة المعتادة واسقِ عند الإنبات.'),
    'wait_window': ('Wait for the recommended planting window for this crop.',
                    "Attendez la fenêtre de plantation recommandée pour cette culture.",
                    'انتظر الفترة الموصى بها لزراعة هذا المحصول.'),
    'recommend_low_water': ('Prefer low-water crops for this season.',
                            "Préférez des cultures économes en eau pour cette saison.",
                            'يفضّل اختيار محاصيل قليلة الاستهلاك للماء هذا الموسم.'),
    'lean_low_water': ('Consider shifting part of the area to low-water crops.',
                       "Envisagez de basculer une partie de la surface vers des "
                       "cultures économes en eau.",
                       'فكّر في تحويل جزء من المساحة إلى محاصيل قليلة الاستهلاك للماء.'),
    'normal_choice': ('The usual crop choice remains suitable for this season.',
                      "Le choix habituel de culture reste adapté à cette saison.",
                      'الخيار المعتاد للمحصول يبقى مناسباً هذا الموسم.'),
    'mandatory': ('Apply mandatory water restrictions now: stop non-essential use '
                  'and protect drinking-water supply.',
                  "Appliquez des restrictions d'eau obligatoires : arrêtez les usages "
                  "non essentiels et protégez l'eau potable.",
                  'طبّق قيوداً إلزامية على الماء الآن: أوقف الاستخدامات غير الضرورية '
                  'واحمِ مياه الشرب.'),
    'strong': ('Reduce water use now: prioritise essential needs and repair leaks.',
               "Réduisez la consommation d'eau : priorisez l'essentiel et réparez les fuites.",
               'قلّل استهلاك الماء: أعطِ الأولوية للاحتياجات الأساسية وأصلح التسربات.'),
    'voluntary': ('Voluntary savings are advisable: irrigate at night and avoid losses.',
                  "Des économies volontaires sont conseillées : irriguez la nuit et "
                  "évitez les pertes.",
                  'يُنصح بترشيد طوعي: اسقِ ليلاً وتجنّب الفاقد.'),
    'none': ('No water restriction is needed at this time.',
             "Aucune restriction d'eau n'est nécessaire actuellement.",
             'لا حاجة لقيود على الماء حالياً.'),
    'stress_watch': ('Watch the crop closely: heat and water stress can cut yield at '
                     'this stage.',
                     "Surveillez la culture de près : le stress hydrique et thermique "
                     "peut réduire le rendement à ce stade.",
                     'راقب المحصول بدقة: الإجهاد المائي والحراري قد يخفض المردود في هذه المرحلة.'),
    'routine': ('Routine crop care is sufficient; keep monitoring as usual.',
                "L'entretien habituel suffit ; poursuivez la surveillance normale.",
                'العناية المعتادة كافية، وواصل المراقبة بشكل طبيعي.'),
    'no_data': ('No reliable drought index is available for this region yet, so no '
                'data-based recommendation can be given.',
                "Aucun indice de sécheresse fiable n'est encore disponible pour cette "
                "région : aucune recommandation fondée sur les données n'est possible.",
                'لا يتوفر مؤشر جفاف موثوق لهذه المنطقة بعد، لذا لا يمكن إعطاء توصية مبنية على البيانات.'),
    'inform': ('Use the figures above to plan your next operations.',
               "Utilisez les chiffres ci-dessus pour planifier vos prochaines opérations.",
               'استعن بالأرقام أعلاه لتخطيط عملياتك القادمة.'),
}

LEVEL_TEXT = {
    'normal': ('Normal', 'Normal', 'طبيعي'),
    'mild': ('Mild drought', 'Sécheresse légère', 'جفاف طفيف'),
    'moderate': ('Moderate drought', 'Sécheresse modérée', 'جفاف متوسط'),
    'severe': ('Severe drought', 'Sécheresse sévère', 'جفاف حاد'),
    'extreme': ('Extreme drought', 'Sécheresse extrême', 'جفاف شديد جداً'),
    'unknown': ('unknown', 'inconnu', 'غير معروف'),
}

# Yes/no statement derived from the drought probability (deterministic).
VERDICT = {
    'likely': ('Drought is likely next month;',
               'Une sécheresse est probable le mois prochain ;',
               'الجفاف مرجّح الشهر القادم؛'),
    'possible': ('Drought is possible but not likely next month;',
                 'Une sécheresse est possible mais peu probable le mois prochain ;',
                 'الجفاف ممكن لكنه غير مرجّح الشهر القادم؛'),
    'unlikely': ('Drought is not expected next month;',
                 "Une sécheresse n'est pas attendue le mois prochain ;",
                 'لا يُتوقع جفاف الشهر القادم؛'),
}

KNOWLEDGE = {
    'ndvi': ('NDVI (Normalised Difference Vegetation Index) measures vegetation '
             'greenness from satellite imagery: high values mean dense, healthy '
             'vegetation, low values mean sparse or stressed cover.',
             "Le NDVI (indice de végétation par différence normalisée) mesure la "
             "végétation à partir d'images satellitaires : une valeur élevée indique "
             "une végétation dense et saine.",
             'مؤشر NDVI يقيس كثافة الغطاء النباتي من صور الأقمار الصناعية: القيم '
             'المرتفعة تعني غطاءً كثيفاً وسليماً والمنخفضة تعني غطاءً ضعيفاً أو مجهداً.'),
    'spei': ('SPEI (Standardised Precipitation-Evapotranspiration Index) is the '
             'drought index used here: it compares rainfall minus atmospheric water '
             'demand against the long-term climate record. Below -0.5 indicates '
             'drought, below -2.0 is extreme drought.',
             "Le SPEI est l'indice de sécheresse utilisé ici : il compare la pluie "
             "moins la demande évaporative à la climatologie. Sous -0.5 : sécheresse ; "
             "sous -2.0 : sécheresse extrême.",
             'مؤشر SPEI هو مؤشر الجفاف المستخدم هنا: يقارن المطر ناقص الطلب التبخري '
             'بالمعدلات المناخية الطويلة. أقل من -0.5 يعني جفافاً، وأقل من -2.0 جفاف شديد.'),
    'vci': ('VCI (Vegetation Condition Index) compares current greenness with the '
            'best and worst years on record: near 0 means very poor vegetation '
            'conditions, near 100 means very good.',
            "Le VCI compare la végétation actuelle aux meilleures et pires années "
            "enregistrées : proche de 0 = très mauvais état, proche de 100 = très bon.",
            'مؤشر VCI يقارن حالة الغطاء النباتي الحالية بأفضل وأسوأ السنوات المسجلة: '
            'قريب من 0 يعني حالة سيئة جداً وقريب من 100 يعني حالة ممتازة.'),
}


def _loc(pack, lang):
    return pack[{'en': 0, 'fr': 1, 'ar': 2}.get(lang, 0)]


def _headline(facts, lang):
    s = facts.get('summary') or {}
    region = facts.get('region')
    level = _loc(LEVEL_TEXT.get((s.get('risk_level') or 'unknown').lower(),
                                LEVEL_TEXT['unknown']), lang)
    score = s.get('risk_score')
    prob = s.get('probability_drought_next_month_pct')
    source = s.get('risk_source')
    verdict = s.get('next_month_verdict')
    lead = _loc(VERDICT[verdict], lang) + ' ' if verdict in VERDICT else ''
    if lang == 'fr':
        text = f'{lead}{region} : {level}'
        if score is not None:
            text += f' (score {score}/100)'
        if prob is not None:
            text += f', probabilité de sécheresse le mois prochain {prob}%'
        return f'{text}. Source : {_tr(source, lang)}.'
    if lang == 'ar':
        text = f'{lead}{region}: {level}'
        if score is not None:
            text += f' (الدرجة {score}/100)'
        if prob is not None:
            text += f'، واحتمال الجفاف الشهر القادم {prob}%'
        return f'{text}. المصدر: {_tr(source, lang)}.'
    text = f'{lead}{region}: {level}'
    if score is not None:
        text += f' (score {score}/100)'
    if prob is not None:
        text += f', probability of drought next month {prob}%'
    return f'{text}. Source: {source}.'


# Fixed English phrases that facts/rules produce; translated when the answer is
# written so French and Arabic answers do not mix in English fragments.
_PHRASES = {
    'grid scenario forecast (SPEI-3, next month)': (
        'prévision par scénarios de la grille (SPEI-3, mois prochain)',
        'توقعات سيناريوهات الشبكة (SPEI-3، الشهر القادم)'),
    'observed SPEI-3 (no forecast available)': (
        'SPEI-3 observé (aucune prévision disponible)',
        'SPEI-3 المرصود (لا توجد توقعات)'),
    'insufficient data': ('données insuffisantes', 'بيانات غير كافية'),
    'SPEI-3 has verified forecast skill only 1-2 months ahead': (
        'la prévision du SPEI-3 n\'est validée que sur 1 à 2 mois',
        'توقعات SPEI-3 موثقة المهارة لمدة 1-2 شهر فقط'),
    'satellite soil moisture is very low': (
        "l'humidité du sol (satellite) est très faible",
        'رطوبة التربة من الأقمار الصناعية منخفضة جداً'),
    'vegetation greenness declined over the last 90 days': (
        "la verdure de la végétation a diminué ces 90 derniers jours",
        'انخفض اخضرار الغطاء النباتي خلال آخر 90 يوماً'),
    'SPEI-3 has been deteriorating over the last three months': (
        'le SPEI-3 se dégrade depuis trois mois',
        'يتدهور مؤشر SPEI-3 منذ ثلاثة أشهر'),
    'SPEI-3 is missing, so no reliable drought level can be stated': (
        "le SPEI-3 est absent : aucun niveau de sécheresse fiable ne peut être donné",
        'مؤشر SPEI-3 غير متوفر، لذا لا يمكن تحديد مستوى جفاف موثوق'),
}
_PHRASE_PATTERNS = (
    (re.compile(r'^rain for (.+) is provisional \(ERA5-Land scaled to CHIRPS\)$'),
     'la pluie de {0} est provisoire (ERA5-Land calé sur CHIRPS)',
     'أمطار {0} أولية (ERA5-Land معايَر على CHIRPS)'),
    (re.compile(r'^no data are stored for (.+)$'),
     'aucune donnée enregistrée pour {0}',
     'لا توجد بيانات مخزنة لـ {0}'),
    (re.compile(r'^no climate data exist for this region.*$'),
     "aucune donnée climatique pour cette région (la grille du bassin couvre Ichkeul uniquement)",
     'لا توجد بيانات مناخية لهذه المنطقة (شبكة الحوض تغطي إشكل فقط)'),
    (re.compile(r'^the stored ET0 values look implausibly low.*$'),
     "les valeurs d'ET0 enregistrées semblent trop basses ; le SPEI peut être affecté - vérifiez l'import",
     'قيم ET0 المخزنة تبدو منخفضة بشكل غير معقول؛ قد يتأثر SPEI - تحقق من الاستيراد'),
)


def _tr(text, lang):
    """Translate one fixed phrase from the facts/rules into `lang`."""
    if not text or lang not in ('fr', 'ar'):
        return text
    idx = 0 if lang == 'fr' else 1
    if text in _PHRASES:
        return _PHRASES[text][idx]
    for rx, fr, ar in _PHRASE_PATTERNS:
        m = rx.match(text)
        if m:
            return (fr, ar)[idx].format(*m.groups())
    return text


def _context_lines(facts, lang, keys=None):
    """Data-driven context sentences, only for values that exist.

    Each sentence has a key (rain, temp, balance, spei, soil, ndvi,
    requested); `keys` keeps only the ones a question asked about, in that
    order, so "how much did it rain?" is answered with rainfall alone.
    """
    climate = facts.get('climate') or {}
    drought = facts.get('drought') or {}
    rs = facts.get('remote_sensing') or {}
    out = {}

    def pick(en, fr, ar):
        return fr if lang == 'fr' else ar if lang == 'ar' else en

    rain30 = climate.get('rain_30d_mm')
    clim = climate.get('rain_month_climatology_mm')
    deficit = climate.get('rain_month_deficit_pct')
    if rain30 is not None:
        line = pick(f'Rainfall over the last 30 days: {rain30} mm',
                    f'Pluie des 30 derniers jours : {rain30} mm',
                    f'أمطار آخر 30 يوماً: {rain30} مم')
        if clim is not None:
            line += pick(f' (monthly average {clim} mm)', f' (moyenne du mois : {clim} mm)',
                         f' (المعدل الشهري: {clim} مم)')
        if deficit is not None:
            line += pick(f', a {deficit}% deviation', f', écart {deficit}%', f'، الفارق {deficit}%')
        out['rain'] = line + '.'

    tmean, tmax, tmin = climate.get('tmean_30d_c'), climate.get('tmax_30d_c'), climate.get('tmin_30d_c')
    if tmean is not None:
        line = pick(f'Mean temperature over the last 30 days: {tmean} °C',
                    f'Température moyenne des 30 derniers jours : {tmean} °C',
                    f'متوسط الحرارة خلال آخر 30 يوماً: {tmean} °م')
        if tmax is not None and tmin is not None:
            line += pick(f' (from {tmin} to {tmax} °C)', f' (de {tmin} à {tmax} °C)',
                         f' (من {tmin} إلى {tmax} °م)')
        out['temp'] = line + '.'

    balance = climate.get('water_balance_30d_mm')
    et0 = climate.get('et0_30d_mm')
    if balance is not None:
        out['balance'] = pick(f'30-day water balance: {balance} mm (atmospheric demand {et0} mm).',
                              f'Bilan hydrique sur 30 jours : {balance} mm (demande évaporative {et0} mm).',
                              f'الرصيد المائي خلال 30 يوماً: {balance} مم (الطلب التبخري {et0} مم).')

    spei3 = drought.get('spei_3month')
    if spei3 is not None:
        change = drought.get('spei_3month_change_3m')
        line = pick(f'Observed SPEI-3: {spei3}', f'SPEI-3 observé : {spei3}', f'مؤشر SPEI-3 المرصود: {spei3}')
        if change is not None:
            line += pick(f' (change over 3 months {change:+})', f' (évolution sur 3 mois {change:+})',
                         f' (التغير خلال 3 أشهر {change:+})')
        out['spei'] = line + '.'

    soil = rs.get('soil_moisture_pct')
    if soil is not None:
        out['soil'] = pick(f'Satellite soil moisture: {soil}%.', f'Humidité du sol (satellite) : {soil}%.',
                           f'رطوبة التربة (الأقمار الصناعية): {soil}%.')
    ndvi = rs.get('ndvi')
    if ndvi is not None:
        trend = rs.get('ndvi_trend_90d')
        line = pick(f'Vegetation index NDVI: {ndvi}', f'Indice de végétation NDVI : {ndvi}',
                    f'مؤشر الغطاء النباتي NDVI: {ndvi}')
        if trend is not None:
            line += pick(f' (90-day trend {trend:+})', f' (tendance sur 90 jours {trend:+})',
                         f' (الاتجاه خلال 90 يوماً {trend:+})')
        out['ndvi'] = line + '.'

    requested = facts.get('requested_period')
    if requested and requested.get('rain_mm') is not None:
        month, year, days = requested.get('month'), requested.get('year') or '', requested.get('days')
        rain = requested['rain_mm']
        if days:
            line = pick(f'{month} {year}: {rain} mm of rain over {days} days',
                        f'{month} {year} : {rain} mm de pluie sur {days} jours',
                        f'{month} {year}: {rain} مم مطر خلال {days} يوماً')
        else:
            line = pick(f'{month} {year}: {rain} mm of rain',
                        f'{month} {year} : {rain} mm de pluie',
                        f'{month} {year}: {rain} مم مطر')
        tm = requested.get('tmean_c')
        if tm is not None:
            line += pick(f', mean temperature {tm} °C', f', température moyenne {tm} °C', f'، ومتوسط الحرارة {tm} °م')
        out['requested'] = line + '.'

    order = keys or ('rain', 'balance', 'spei', 'soil', 'ndvi', 'requested')
    return [out[k] for k in order if k in out]


# What each question is about: only these lines are written, nothing else.
INTENT_LINES = {
    'rainfall': ('requested', 'rain'),
    'temperature': ('requested', 'temp'),
    'soil_moisture': ('soil',),
    'vegetation_health': ('ndvi',),
    'historical': ('requested', 'rain', 'temp'),
    'drought_status': ('spei',),
    'irrigation': ('rain', 'balance'),
    'water_reduction': ('balance',),
    'planting': ('rain', 'spei'),
    'crop_care': ('balance',),
}
# Decision questions start with the region's drought status and end with the action.
DECISION_INTENTS = ('drought_status', 'irrigation', 'planting', 'water_reduction', 'crop_care')

NOT_STORED = ('No {what} data is stored for {region} yet.',
              'Aucune donnée de {what} n’est encore enregistrée pour {region}.',
              'لا توجد بعد معطيات {what} مسجلة لمنطقة {region}.')
METRIC_NAME = {
    'rainfall': ('rainfall', 'pluie', 'الأمطار'), 'temperature': ('temperature', 'température', 'الحرارة'),
    'soil_moisture': ('soil moisture', 'humidité du sol', 'رطوبة التربة'),
    'vegetation_health': ('vegetation', 'végétation', 'الغطاء النباتي'),
    'historical': ('history', 'historique', 'التاريخ'),
}
OUT_OF_SCOPE = (
    'I can only answer from the data in this application (your farm, the weather, drought forecasts, climate '
    'measurements and the platform pages), and I have no information on that. Ask me about watering, '
    'fertiliser, pests, the weather, rainfall, temperatures or the drought outlook.',
    'Je ne réponds qu’à partir des données de cette application (votre parcelle, la météo, les prévisions de '
    'sécheresse, les mesures climatiques et les pages de la plateforme), et je n’ai pas d’information à ce '
    'sujet. Posez-moi une question sur l’arrosage, les engrais, les ravageurs, la météo, la pluie, les '
    'températures ou la sécheresse.',
    'أجيب فقط من بيانات هذا التطبيق (ضيعتك، الطقس، توقعات الجفاف، القياسات المناخية وصفحات المنصة)، وليست '
    'لدي معلومات عن ذلك. اسألني عن السقي أو الأسمدة أو الآفات أو الطقس أو الأمطار أو درجات الحرارة أو '
    'توقعات الجفاف.')


ORIENTATION = {
    'greeting': ('Hello. I am AgroAI, the agronomic assistant of this drought '
                 'platform. I can explain the current drought level for your region, '
                 'the 1-month outlook, irrigation timing, what to plant '
                 'now, how to save water, and what the satellite indicators show.',
                 "Bonjour. Je suis AgroAI, l'assistant agronomique de la plateforme. "
                 "Je peux expliquer le niveau de sécheresse actuel, la prévision à "
                 "1 mois, le calendrier d'irrigation, ce qu'il faut planter, "
                 "comment économiser l'eau et ce que montrent les indicateurs satellites.",
                 'مرحباً. أنا AgroAI، المساعد الزراعي لمنصة الجفاف. يمكنني شرح مستوى '
                 'الجفاف الحالي، وتوقع الشهر القادم، ومواعيد السقي، وما يمكن '
                 'زراعته الآن، وكيفية ترشيد الماء، وما تُظهره مؤشرات الأقمار الصناعية.'),
    'help': ('I answer from this platform\'s own measurements: SPEI drought indices, '
             'rainfall, temperature, evapotranspiration, satellite vegetation and soil '
             'moisture, plus crop-type forecasts. Pick a region and ask about drought '
             'risk, irrigation, planting, or water saving.',
             "Je réponds à partir des mesures de la plateforme : indices de sécheresse "
             "SPEI, pluie, température, évapotranspiration, végétation satellite et "
             "humidité du sol, ainsi que les prévisions par culture. Choisissez une "
             "région et interrogez-moi sur le risque, l'irrigation ou l'économie d'eau.",
             'أجيب من قياسات المنصة نفسها: مؤشرات SPEI، والأمطار، والحرارة، '
             'والتبخر-النتح، والغطاء النباتي ورطوبة التربة من الأقمار الصناعية. '
             'اختر منطقة واسأل عن خطر الجفاف أو السقي أو الزراعة أو ترشيد الماء.'),
}


def _knowledge_text(question, facts, lang):
    text = (question or '').lower()
    for key, pack in KNOWLEDGE.items():
        if key in text:
            quote = _loc(pack, lang)
            break
    else:
        quote = _loc(KNOWLEDGE['spei'], lang)
    context = _context_lines(facts, lang)
    return ' '.join([quote] + context[:2])


# ---------------------------------------------------------------------------
# WEBSITE GUIDE: structured sub-topic answers + smart dispatcher
# ---------------------------------------------------------------------------
# Each entry: (en_answer, fr_answer, ar_answer)
_WG = {
    'overview': (
        "APWRS / ABCDry is an advanced agricultural drought monitoring, climate forecasting, "
        "and decision-support platform for Mediterranean farming basins in Tunisia (Ichkeul, "
        "Medjerda, Kairouan, Siliana, Cap Bon, Zaghouan, Bizerte, Jendouba, Beja, and more). "
        "It combines 30 years of satellite data, ground weather stations, and machine-learning "
        "models to help farmers, agronomists, and water-resource managers anticipate water stress, "
        "optimise irrigation, and prevent crop failure. "
        "Main pages: Dashboard (/dashboard/), SPEI Outlook (/analysis/spei-outlook/), "
        "Historical Trends (/historical/), Data Ingestion (/data-ingestion/), "
        "Metrics Browser (/metrics/browser/), Calculations (/analysis/calculations/), "
        "and Data Exports (/analysis/).",
        "APWRS / ABCDry est une plateforme avancée de surveillance de la sécheresse, de "
        "prévision climatique et d'aide à la décision agricole pour les bassins méditerranéens "
        "tunisiens (Ichkeul, Medjerda, Kairouan, Cap Bon, etc.). Elle combine 30 ans de données "
        "satellitaires, des stations météo de terrain et des modèles ML pour anticiper le stress "
        "hydrique et optimiser l'irrigation. "
        "Pages principales : Tableau de bord (/dashboard/), Prévisions SPEI (/analysis/spei-outlook/), "
        "Tendances historiques (/historical/), Ingestion de données (/data-ingestion/), "
        "Navigateur de métriques (/metrics/browser/), Formules (/analysis/calculations/), "
        "et Exports (/analysis/).",
        "منصة APWRS / ABCDry هي نظام متقدم لمراقبة الجفاف والتنبؤ بالمناخ ودعم القرار الزراعي "
        "للأحواض الزراعية المتوسطية في تونس (إشكل، مجردة، القيروان، الشمال الشرقي، وغيرها). "
        "تجمع بين 30 عاماً من البيانات الفضائية، ومحطات الطقس الأرضية، ونماذج التعلم الآلي "
        "لمساعدة المزارعين على تفادي الإجهاد المائي وتحسين الري. "
        "الصفحات الرئيسية: لوحة التحكم (/dashboard/)، توقعات SPEI (/analysis/spei-outlook/)، "
        "السجلات التاريخية (/historical/)، رفع البيانات (/data-ingestion/)، "
        "مستعرض المقاييس (/metrics/browser/)، المعادلات (/analysis/calculations/)، والتصدير (/analysis/).",
    ),
    'dashboard': (
        "The Interactive Dashboard (/dashboard/) is the command centre of the platform. "
        "It shows: (1) a Leaflet colour-coded basin map (Green = Normal 0–25, Yellow = Moderate 26–50, "
        "Orange = Severe 51–75, Red = Extreme 76–100); (2) live weather dials for 30-day rainfall, "
        "ET₀, temperature, humidity, wind, and solar radiation; (3) a composite Drought Risk Score "
        "gauge (0–100); and (4) a region selector to switch instantly between Tunisian agricultural basins. "
        "The AgroAI chat bubble is also accessible from every page.",
        "Le Tableau de bord interactif (/dashboard/) est le centre de contrôle de la plateforme. "
        "Il affiche : (1) une carte Leaflet des bassins avec code couleur (Vert = Normal 0–25, "
        "Jaune = Modéré 26–50, Orange = Sévère 51–75, Rouge = Extrême 76–100) ; "
        "(2) des jauges météo en temps réel (pluie 30j, ET₀, température, humidité, vent, rayonnement) ; "
        "(3) un score de risque de sécheresse composite (0–100) ; "
        "(4) un sélecteur de région pour passer instantanément d'un bassin à l'autre.",
        "لوحة التحكم التفاعلية (/dashboard/) هي مركز القيادة للمنصة. "
        "تعرض: (1) خريطة Leaflet مرمّزة بالألوان (أخضر = طبيعي 0–25، أصفر = متوسط 26–50، "
        "برتقالي = شديد 51–75، أحمر = بالغ 76–100)؛ (2) مؤشرات طقس فورية للأمطار وET₀ والحرارة؛ "
        "(3) مقياس درجة خطر الجفاف المركّب (0–100)؛ "
        "(4) قائمة لاختيار المنطقة والتنقل بين الأحواض الزراعية فوراً.",
    ),
    'spei_outlook': (
        "The Prediction & Climate Forecasting page (/analysis/spei-outlook/) provides full predictive forecasts: "
        "7-day daily weather outlook, 12-month precipitation forecasts (rain) with drought thresholds, 12-month "
        "temperature curves and thermal stress heatmaps, and multi-horizon SPEI-3 drought risk predictions (T+1 to T+6) "
        "powered by XGBoost models and verified against ground truth.",
        "La page de Prévision et Climat (/analysis/spei-outlook/) regroupe l'ensemble des prédictions : météo sur 7 jours, "
        "prévisions de précipitations sur 12 mois (pluie) avec seuil de sécheresse, courbes de température et carte thermique, "
        "ainsi que le risque de sécheresse SPEI-3 multi-horizons (T+1 à T+6) via modèles XGBoost.",
        "صفحة التنبؤات وتوقعات المناخ (/analysis/spei-outlook/) تقدم التنبؤات الكاملة: شريط طقس لـ 7 أيام، "
        "توقعات هطول الأمطار لـ 12 شهراً مع خط عتبة الجفاف، منحنيات درجات الحرارة وخريطة الإجهاد الحراري، "
        "وتوقعات خطر الجفاف SPEI-3 المتعددة الآفاق (T+1 إلى T+6) عبر نماذج XGBoost.",
    ),
    'upload': (
        "To upload data, go to Data Ingestion (/data-ingestion/). "
        "Drag and drop your .xlsx or .csv file into the upload zone (or click to browse). "
        "The system automatically normalises headers, parses dates, detects duplicates, validates rows, "
        "and imports the data. You can download blank sample templates from the same page to match "
        "the expected column layout. Import logs show successfully imported rows and any validation warnings.",
        "Pour importer des données, allez sur Ingestion de données (/data-ingestion/). "
        "Glissez-déposez votre fichier .xlsx ou .csv dans la zone d'upload (ou cliquez pour parcourir). "
        "Le système normalise automatiquement les en-têtes, analyse les dates, détecte les doublons, "
        "valide les lignes et importe les données. Téléchargez des modèles vierges sur la même page. "
        "Les journaux d'importation affichent les lignes importées et les avertissements.",
        "لرفع البيانات، انتقل إلى صفحة استيراد البيانات (/data-ingestion/). "
        "اسحب وأسقط ملف .xlsx أو .csv في منطقة الرفع، أو انقر للاستعراض. "
        "يقوم النظام تلقائياً بتوحيد الأعمدة وتحليل التواريخ واكتشاف التكرارات والتحقق من الصفوف وحفظها. "
        "يمكنك تنزيل نماذج Excel جاهزة من نفس الصفحة. "
        "سجلات الاستيراد تُظهر الصفوف المستوردة بنجاح وأي تحذيرات تحقق.",
    ),
    'export': (
        "To export data: go to Analysis (/analysis/) and click Export CSV (/api/analysis-export/) "
        "or Export Excel (/api/historical-export/) for full multi-year reports. "
        "For raw metric tables, go to Metrics Browser (/metrics/browser/), select a category "
        "(Soil, Climate, Drought, etc.), and click Export to Excel on that page. "
        "Executive PDF summaries can also be generated from the Analysis page.",
        "Pour exporter des données : allez sur Analyse (/analysis/) et cliquez sur Export CSV "
        "(/api/analysis-export/) ou Export Excel (/api/historical-export/) pour des rapports complets. "
        "Pour les tables brutes, allez sur Navigateur de métriques (/metrics/browser/), "
        "choisissez une catégorie et cliquez sur Exporter vers Excel. "
        "Des rapports PDF exécutifs sont aussi disponibles depuis la page Analyse.",
        "لتصدير البيانات: انتقل إلى صفحة التحليل (/analysis/) وانقر على تصدير CSV (/api/analysis-export/) "
        "أو تصدير Excel (/api/historical-export/) للحصول على تقارير كاملة متعددة السنوات. "
        "لجداول المقاييس الخام، انتقل إلى مستعرض المقاييس (/metrics/browser/)، "
        "اختر الفئة (تربة، مناخ، جفاف...) وانقر على تصدير إلى Excel. "
        "تقارير PDF تنفيذية متاحة أيضاً من صفحة التحليل.",
    ),
    'metrics': (
        "The Metrics Browser (/metrics/browser/) lets you view and manage all platform data. "
        "Categories include: Soil Metrics (/metrics/soil/) — moisture, pH, N/P/K, organic matter; "
        "Climate Metrics (/metrics/climate/) — precipitation, ET₀, temperature, humidity, wind, solar; "
        "Drought Indices (/metrics/drought/) — SPEI-1/3/6/12/24, SPI, PDSI; "
        "Agricultural Metrics (/metrics/agricultural/) — crop types, area, stage, irrigation, yield; "
        "Remote Sensing (/metrics/remote-sensing/) — NDVI, NDWI, VCI, LST; "
        "Hydrology (/metrics/hydrology/) — river discharge, groundwater, dam storage. "
        "Use the + Add button to add entries, the Edit icon to modify, and Export to Excel to download.",
        "Le Navigateur de métriques (/metrics/browser/) permet de consulter et gérer toutes les données. "
        "Catégories : Métriques sol (/metrics/soil/) — humidité, pH, N/P/K ; "
        "Métriques climat (/metrics/climate/) — pluie, ET₀, température ; "
        "Indices de sécheresse (/metrics/drought/) — SPEI-1/3/6/12/24, SPI, PDSI ; "
        "Métriques agricoles — cultures, surfaces, stade, rendement ; "
        "Télédétection — NDVI, VCI, LST ; Hydrologie — débit, nappes, barrages. "
        "Bouton + Ajouter pour saisir, icône Modifier pour éditer, et Exporter pour télécharger.",
        "مستعرض المقاييس (/metrics/browser/) يتيح عرض وإدارة جميع بيانات المنصة. "
        "الفئات تشمل: مقاييس التربة (رطوبة، pH، N/P/K)؛ "
        "المناخ (أمطار، ET₀، حرارة، رطوبة، رياح)؛ "
        "مؤشرات الجفاف (SPEI-1/3/6/12/24، SPI، PDSI)؛ "
        "الزراعة (أنواع المحاصيل، المساحات، مرحلة النمو، الري، المردود)؛ "
        "الاستشعار عن بعد (NDVI، VCI، LST)؛ الهيدرولوجيا (تدفق الأنهار، المياه الجوفية، السدود). "
        "زر + إضافة لإدراج سجلات، أيقونة التعديل للتحرير، وزر التصدير لتنزيل Excel.",
    ),
    'calculations': (
        "The Calculations page (/analysis/calculations/) explains all scientific formulas used: "
        "• Hargreaves-Samani ET₀: 0.0023 × Rₐ × (Tmean + 17.8) × √(Tmax − Tmin) "
        "• FAO-56 Penman-Monteith ET₀: combines net radiation, soil heat flux, temperature, wind, and vapour pressure deficit. "
        "• Climatic Water Balance: D = P − ET₀ "
        "• SPEI: fits a 3-parameter log-logistic distribution to D, then converts to a standard normal score. "
        "Use this page to understand exactly how every index on the dashboard is computed.",
        "La page Formules et calculs (/analysis/calculations/) explique toutes les formules scientifiques : "
        "• ET₀ Hargreaves-Samani : 0.0023 × Rₐ × (Tmoy + 17.8) × √(Tmax − Tmin) "
        "• ET₀ FAO-56 Penman-Monteith : combine rayonnement, flux de chaleur, température, vent et déficit de pression. "
        "• Bilan hydrique climatique : D = P − ET₀ "
        "• SPEI : ajustement log-logistique sur D, puis conversion en score normal standard.",
        "صفحة المعادلات (/analysis/calculations/) تشرح جميع الصيغ العلمية المستخدمة: "
        "• ET₀ هارغريفز-ساماني: 0.0023 × Rₐ × (Tوسط + 17.8) × √(Tmax − Tmin) "
        "• ET₀ فاو-56 بينمان-مونتيث: يجمع الإشعاع والحرارة والرياح وعجز الضغط البخاري. "
        "• الميزان المائي: D = P − ET₀ "
        "• SPEI: يُطبّق توزيع لوغاريتمي على D ويحوله إلى نقاط بمتوسط صفر وانحراف معياري واحد.",
    ),
    'assistant': (
        "The AgroAI Assistant is available as a floating chat bubble in the bottom-right corner of every "
        "page, or as a full page at /assistant/. You can ask it anything about: the website and how to "
        "navigate it, agronomic advice (irrigation, planting, drought outlook), and scientific concepts "
        "(SPEI, NDVI, ET₀). It speaks English, French, and Arabic automatically. "
        "Click the microphone icon to speak your question by voice.",
        "L'assistant AgroAI est accessible via la bulle de chat en bas à droite de chaque page, "
        "ou en page complète sur /assistant/. Posez-lui des questions sur le site, la navigation, "
        "les conseils agronomiques (irrigation, semis, sécheresse) et les concepts scientifiques. "
        "Il répond en anglais, français ou arabe automatiquement. "
        "Cliquez sur l'icône microphone pour poser une question vocalement.",
        "مساعد AgroAI متاح كفقاعة دردشة في أسفل يمين كل صفحة، أو كصفحة كاملة على /assistant/. "
        "يمكنك سؤاله عن: كيفية استخدام الموقع، النصائح الزراعية (ري، زراعة، توقعات الجفاف)، "
        "والمفاهيم العلمية (SPEI، NDVI، ET₀). يتحدث عربياً وفرنسياً وإنجليزياً تلقائياً. "
        "انقر على أيقونة الميكروفون للسؤال بالصوت.",
    ),
    'sensors': (
        "The dedicated IoT Sensors page (/sensors/) provides real-time telemetry curves, multi-depth soil "
        "moisture (10cm, 30cm, 60cm), AWS weather station metrics, water hydrology, and sensor node health "
        "(battery and signal). You can also register and manage sensors across agricultural basins. Ground loggers "
        "(LoRaWAN, 4G, Campbell Scientific) can stream telemetry via /api/sensors/ingest/.",
        "La page dédiée aux capteurs IoT (/sensors/) propose des courbes de télémétrie en temps réel, l'humidité du "
        "sol multi-profondeurs (10cm, 30cm, 60cm), la météo AWS, l'hydrologie et l'état des nœuds (batterie et signal). "
        "Vous pouvez également enregistrer et gérer les capteurs sur les bassins agricoles. Les enregistreurs "
        "(LoRaWAN, 4G, Campbell Scientific) transmettent les données via /api/sensors/ingest/.",
        "توفر صفحة أجهزة الاستشعار (/sensors/) منحنيات القياس عن بُعد في الوقت الفعلي، رطوبة التربة على أعماق متعددة "
        "(10، 30، 60 سم)، محطة الطقس، الهيدرولوجيا وصحة العقد (البطارية والإشارة). "
        "يمكن لأجهزة القياس عن بعد (LoRaWAN، 4G) نقل البيانات عبر /api/sensors/ingest/.",
    ),
    'calendar': (
        "The Adaptive Planting Window Calendar (/calendar/) focuses on crop phenological lifecycles (sowing, "
        "growth, critical water periods, harvest) for 9 key Tunisian crops, accompanied by a smart sowing recommender "
        "tailored to soil texture, irrigation system, and drought tolerance.",
        "Le calendrier des semis adaptatif (/calendar/) est dédié aux cycles phénologiques des cultures (semis, "
        "croissance, périodes critiques, récolte) pour 9 cultures tunisiennes clés, avec un moteur de recommandation "
        "de semis adapté à la texture du sol et à l'irrigation.",
        "يركز تقويم مواعيد الزراعة التكيفي (/calendar/) على دورة الحياة الفينولوجية للمحاصيل (البذر، النمو، الفترات الحساسة، "
        "الحصاد) لـ 9 محاصيل رئيسية، مع محرك توصيات ذكي لمواعيد البذر وفق قوام التربة ونظام الري.",
    ),
    'map': (
        "The interactive Leaflet map on the Dashboard (/dashboard/) colour-codes each Tunisian "
        "agricultural basin by its current Drought Risk Score: Green (0–25 Normal), Yellow (26–50 "
        "Moderate), Orange (51–75 Severe), Red (76–100 Extreme). Click any basin marker to drill into "
        "its detailed weather and drought data. Use the Region Selector dropdown to switch regions.",
        "La carte Leaflet interactive du Tableau de bord (/dashboard/) code chaque bassin tunisien "
        "par son score de risque : Vert (0–25 Normal), Jaune (26–50 Modéré), Orange (51–75 Sévère), "
        "Rouge (76–100 Extrême). Cliquez sur un marqueur pour voir les détails. "
        "Utilisez le sélecteur de région pour changer de bassin.",
        "خريطة Leaflet التفاعلية في لوحة التحكم (/dashboard/) ترمّز كل حوض زراعي تونسي بلون حسب "
        "درجة خطر الجفاف: أخضر (0–25 طبيعي)، أصفر (26–50 متوسط)، برتقالي (51–75 شديد)، "
        "أحمر (76–100 بالغ). انقر على أي علامة للاطلاع على التفاصيل. "
        "استخدم قائمة تحديد المنطقة للتنقل بين الأحواض.",
    ),
    'historical': (
        "The Historical Trends page (/historical/) provides 30-year climatological baselines "
        "from 1996 to the present day. It includes monthly precipitation anomalies and deficits "
        "compared to the 30-year normal, historical drought chronology heatmaps, and multi-year "
        "timelines showing past drought episodes across all Tunisian regions.",
        "La page Tendances historiques (/historical/) fournit des données climatologiques sur 30 ans "
        "(depuis 1996). Elle inclut les anomalies et déficits pluviométriques mensuels par rapport "
        "à la normale, les cartes thermiques de chronologie des sécheresses passées, et les chronologies "
        "pluriannuelles des épisodes de sécheresse par région.",
        "صفحة السجلات التاريخية (/historical/) توفر بيانات مناخية لـ 30 عاماً (منذ 1996). "
        "تتضمن شذوذات الأمطار الشهرية مقارنةً بالمعدل الطبيعي، وخرائط حرارية لأحداث الجفاف التاريخية، "
        "وجداول زمنية متعددة السنوات لكافة مناطق الأحواض التونسية.",
    ),
    'login': (
        "Users log in at /login/. The platform uses role-based access control: Farmer, Agronomist, "
        "Manager, and Administrator roles. User and account management is handled via the Admin Panel "
        "at /admin-panel/. Administrators can create accounts, assign roles, and manage access.",
        "Les utilisateurs se connectent sur /login/. La plateforme utilise un contrôle d'accès basé "
        "sur les rôles : Agriculteur, Agronome, Gestionnaire, Administrateur. La gestion des comptes "
        "se fait via le Panneau d'administration (/admin-panel/).",
        "يتم تسجيل الدخول عبر /login/. تستخدم المنصة التحكم في الوصول المبني على الأدوار: "
        "مزارع، زراعي، مدير، مسؤول. تتم إدارة الحسابات عبر لوحة الإدارة (/admin-panel/).",
    ),
    'datasets': (
        "APWRS draws from four data sources: "
        "(1) CHIRPS 0.05° gridded daily rainfall (Climate Hazards Group); "
        "(2) ECMWF ERA5 reanalysis for temperature, wind, humidity, and solar radiation; "
        "(3) Google Earth Engine MODIS and Sentinel-2 for NDVI, VCI, and Land Surface Temperature; "
        "(4) Local ground weather stations and deployed IoT field sensors. "
        "Historical records span from 1 January 1996 to the present day.",
        "APWRS utilise quatre sources de données : (1) CHIRPS pluie journalière 0.05° ; "
        "(2) ECMWF ERA5 pour température, vent, humidité et rayonnement ; "
        "(3) Google Earth Engine (MODIS et Sentinel-2) pour NDVI, VCI et LST ; "
        "(4) Stations météo locales et capteurs IoT déployés sur le terrain. "
        "Les données historiques couvrent du 1er janvier 1996 à aujourd'hui.",
        "تعتمد APWRS على أربعة مصادر بيانات: (1) أمطار CHIRPS اليومية بدقة 0.05°؛ "
        "(2) إعادة تحليل ECMWF ERA5 للحرارة والرياح والرطوبة والإشعاع الشمسي؛ "
        "(3) Google Earth Engine (MODIS وSentinel-2) لمؤشرات NDVI وVCI ودرجة حرارة السطح؛ "
        "(4) محطات الطقس الأرضية ومستشعرات IoT الميدانية. "
        "السجلات التاريخية تمتد من 1 يناير 1996 حتى اليوم.",
    ),
}

# Map of question keywords → sub-topic key
_WG_RULES = [
    ('upload', ['upload', 'ingest', 'import', 'televerser', 'rafe', 'importer', 'fichier',
                'رفع', 'استيراد', 'تحميل ملف', 'file', 'xlsx', 'csv', 'excel']),
    ('export', ['export', 'download', 'telecharger', 'rapport', 'report', 'pdf',
                'تصدير', 'تنزيل', 'تقرير']),
    ('spei_outlook', ['spei outlook', 'outlook', 'forecast', 'prevision', 'prediction',
                      'ml forecast', 'next month', 'probability', 'probabilite',
                      'توقعات', 'تنبؤ', 'الشهر القادم']),
    ('dashboard', ['dashboard', 'tableau de bord', 'risk map', 'risk score', 'gauge',
                   'weather dial', 'لوحة', 'خريطة', 'مقياس']),
    ('map', ['map', 'carte', 'basin', 'bassin', 'colour', 'color', 'green', 'red',
             'خريطة', 'حوض', 'لون']),
    ('metrics', ['metric', 'soil', 'climate', 'drought index', 'soil moisture',
                 'add entry', 'edit entry', 'delete', 'browser', 'navigateur',
                 'مقاييس', 'تربة', 'مناخ', 'مستعرض']),
    ('calculations', ['formula', 'formule', 'calculation', 'calcul', 'hargreaves',
                      'penman', 'water balance', 'bilan', 'معادلة', 'حساب', 'هارغريفز']),
    ('assistant', ['assistant', 'chatbot', 'agroai', 'chat', 'voice', 'microphone',
                   'مساعد', 'دردشة', 'صوت']),
    ('sensors', ['sensor', 'iot', 'capteur', 'telemetry', 'lorawan', 'مستشعر', 'حساس']),
    ('calendar', ['calendar', 'calendrier', 'sowing', 'planting', 'crop lifecycle', 'semis', 'date de semis',
                  'recommender', 'تقويم', 'بذر', 'مواعيد الزراعة', 'غراسة']),
    ('historical', ['history', 'historical', 'historique', 'past', 'trend', '1996',
                    '30 year', '30-year', 'تاريخي', 'السجلات', 'ماضي']),
    ('login', ['login', 'account', 'user', 'role', 'admin', 'connexion', 'compte',
               'تسجيل', 'حساب', 'مستخدم', 'مسؤول']),
    ('datasets', ['data source', 'chirps', 'era5', 'ecmwf', 'sentinel', 'modis',
                  'earth engine', 'dataset', 'donnees source', 'مصدر البيانات']),
]

WEBSITE_ORIENTATION = {
    'en': _WG['overview'][0],
    'fr': _WG['overview'][1],
    'ar': _WG['overview'][2],
}


def _website_guide_answer(question, lang):
    """Match the question to the most specific website guide sub-topic.

    Falls back to the full platform overview when no specific topic is matched.
    """
    q = question.lower() if question else ''
    idx = {'en': 0, 'fr': 1, 'ar': 2}.get(lang, 0)
    for topic, keywords in _WG_RULES:
        if any(kw in q for kw in keywords):
            return _WG[topic][idx]
    return _WG['overview'][idx]


def _website_guide_specific(question):
    """Whether a specific guide section (not the overview) matches the question."""
    q = question.lower() if question else ''
    return any(any(kw in q for kw in keywords) for _topic, keywords in _WG_RULES)


def _website_guide_context():
    """Return a compact, LLM-friendly reference block from the PLATFORM_GUIDE.

    This is injected into the LLM prompt for every website_guide question so
    the model has grounded documentation even when RAG retrieval is empty.
    """
    try:
        from pathlib import Path
        from django.conf import settings as _settings
        guide_path = Path(getattr(_settings, 'BASE_DIR', Path.cwd())) / 'docs' / 'PLATFORM_GUIDE.md'
        if guide_path.exists():
            text = guide_path.read_text(encoding='utf-8', errors='ignore')
            # Trim to 3000 chars to fit in prompt
            return text[:3000]
    except Exception:
        pass
    return ''


def fallback_answer(facts, intent, rules, lang='en', question=''):
    """Deterministic answer, limited to what the question asked about."""
    if intent == 'website_guide':
        return _website_guide_answer(question, lang)
    if intent == 'freeform':
        return _loc(OUT_OF_SCOPE, lang)
    if intent in ('greeting', 'help'):
        return _loc(ORIENTATION[intent], lang)
    if intent == 'knowledge':
        return _knowledge_text(question, facts, lang)
    parts = []
    decision = intent in DECISION_INTENTS
    if decision:
        parts.append(_headline(facts, lang))
    lines = _context_lines(facts, lang, INTENT_LINES.get(intent))
    if not lines and not decision:
        what = _loc(METRIC_NAME.get(intent, METRIC_NAME['historical']), lang)
        lines = [_loc(NOT_STORED, lang).format(what=what, region=facts.get('region') or '—')]
    parts.extend(lines)
    if decision:
        action = rules.get('action')
        if action and action != 'inform':
            parts.append(_loc(ACTIONS.get(action, ACTIONS['inform']), lang))
        note = rules.get('priority_note')
        if note:
            prefix = {'en': 'Technical note: ', 'fr': 'Note technique : ',
                      'ar': 'ملاحظة فنية: '}.get(lang, 'Technical note: ')
            parts.append(prefix + _tr(note, lang) + '.')
    warnings = facts.get('data_warnings') or []
    if warnings:
        prefix = {'en': 'Data note: ', 'fr': 'Données : ',
                  'ar': 'بيانات: '}.get(lang, 'Data note: ')
        parts.append(prefix + '; '.join(_tr(w, lang) for w in warnings) + '.')
    return ' '.join(part for part in parts if part)


def _json_safe(value):
    """Make facts JSON-serialisable and hide internal keys."""
    from datetime import date, datetime
    from decimal import Decimal
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items() if not k.startswith('_')}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    return value


def data_signature(facts):
    """Identifies the data snapshot an answer was built from (cache safety)."""
    return '|'.join(str(x) for x in (
        facts.get('measured_until'), facts.get('climate_rows'),
        (facts.get('drought') or {}).get('as_of'),
        (facts.get('drought') or {}).get('spei_3month'),
        (facts.get('forecast') or {}).get('generated_at'),
        (facts.get('forecast') or {}).get('feature_month'),
        (facts.get('summary') or {}).get('risk_score'),
        facts.get('stations_aggregated'),
    ))


NO_ANSWER = 'NO_ANSWER'

SYSTEM_PROMPT = """You are AgroAI, the assistant of the APWRS / ABCDry drought and agricultural platform.
You answer ONLY from the REGIONAL FACTS and the REFERENCE passages given in the message. They are your only source of truth.

Rules:
1. Answer exactly the question asked, in 1 to 3 short sentences. Do not add other metrics, advice or topics that were not asked.
2. Use only information that appears in the FACTS or the REFERENCE. Never use your general knowledge, never guess, never estimate.
3. Every number you write must be copied from the FACTS or the REFERENCE. Never round, convert or invent a number.
4. If the FACTS and the REFERENCE do not contain the answer, reply with exactly: NO_ANSWER
5. Never contradict the drought level, the risk score or the recommended action.
   Never rank, compare or recommend crops unless the FACTS contain that exact ranking.
6. Never output internal labels ('REFERENCE', 'FACTS', 'source:', 'relevance'), SQL, code, table names or row counts.
7. Write in {language}, in a friendly, practical tone for a farmer."""

# Facts each intent may talk about: the model only sees what the question needs.
PROMPT_FACTS = {
    'rainfall': ('region', 'recent_30d_rain_mm', 'rain_this_month_mm', 'rain_month_average_mm', 'requested_period'),
    'temperature': ('region', 'recent_30d_mean_temp_c', 'recent_30d_max_temp_c', 'recent_30d_min_temp_c',
                    'requested_period'),
    'soil_moisture': ('region', 'soil_moisture_pct'),
    'vegetation_health': ('region', 'vegetation_ndvi'),
    'historical': ('region', 'requested_period', 'recent_30d_rain_mm'),
    'drought_status': ('region', 'risk_score', 'risk_level', 'probability_drought_next_month_pct',
                       'next_month_verdict', 'spei_3month'),
}


def _facts_for_prompt(facts, intent):
    """Concise, relevant facts representation to prevent data dumps and hallucination."""
    summary = facts.get('summary') or {}
    climate = facts.get('climate') or {}
    drought = facts.get('drought') or {}
    remote = facts.get('remote_sensing') or {}
    clean = {
        'region': facts.get('region'),
        'risk_score': summary.get('risk_score'),
        'risk_level': summary.get('risk_level'),
        'probability_drought_next_month_pct': summary.get('probability_drought_next_month_pct'),
        'next_month_verdict': summary.get('next_month_verdict'),
        'recent_30d_rain_mm': climate.get('rain_30d_mm'),
        'rain_this_month_mm': climate.get('rain_this_month_mm'),
        'rain_month_average_mm': climate.get('rain_month_climatology_mm'),
        'recent_30d_mean_temp_c': climate.get('tmean_30d_c'),
        'recent_30d_max_temp_c': climate.get('tmax_30d_c'),
        'recent_30d_min_temp_c': climate.get('tmin_30d_c'),
        'recent_30d_et0_mm': climate.get('et0_30d_mm'),
        'spei_3month': drought.get('spei_3month'),
        'vegetation_ndvi': remote.get('ndvi'),
        'soil_moisture_pct': remote.get('soil_moisture_pct'),
        'requested_period': facts.get('requested_period'),
    }
    keep = PROMPT_FACTS.get(intent)
    if keep:
        clean = {k: v for k, v in clean.items() if k in keep}
    return {k: v for k, v in clean.items() if v is not None}


def llm_answer(question, facts, rules, intent, lang, history=None, repair_bad=None,
               context=None):
    """Ask the local model to explain the (already computed) facts.

    Returns (text_or_None, model_name). Any failure returns None so the
    caller falls back to the deterministic answer. ``repair_bad`` lists
    numbers from a previous attempt that were not found in the facts.
    ``context`` is the retrieved reference material (see :mod:`retrieval`).
    """
    if not resolve_model():
        return None, ''
    action = rules.get('action')
    action_sentence = (_loc(ACTIONS.get(action), 'en')
                       if action and action != 'inform' else '')
    verdict_code = (facts.get('summary') or {}).get('next_month_verdict')
    verdict = (_loc(VERDICT[verdict_code], 'en').rstrip(';')
               if verdict_code in VERDICT else '')
    instruction = ''
    if repair_bad:
        instruction = ('\n\nCORRECTION REQUIRED: your previous answer used these '
                       'numbers which are NOT in FACTS: '
                       + ', '.join(str(x) for x in repair_bad)
                       + '. Rewrite the answer using only numbers copied from FACTS.')
    messages = [{'role': 'system',
                 'content': SYSTEM_PROMPT.format(language=LANGUAGES[lang])}]
    for turn in list(history or [])[-6:]:
        content = (turn.get('content') or '').strip()
        if not content:
            continue
        role = 'assistant' if turn.get('role') in ('assistant', 'ai', 'bot') else 'user'
        messages.append({'role': role, 'content': content[:1500]})
    context_block = ''
    if context:
        try:
            from . import retrieval
            context_block = retrieval.prompt_block(context)
        except Exception as exc:                   # noqa: BLE001
            logger.warning('assistant: retrieval context unavailable (%s)', exc)
    if intent == 'website_guide':
        guide_text = _website_guide_context()
        specific = _website_guide_answer(question, lang)
        facts_block = (
            'ACTIVE REGION: ' + str(facts.get('region') or 'None') + '\n\n'
            'SPECIFIC GUIDE SECTION (answer this question using it):\n' + specific + '\n\n'
            + ('FULL PLATFORM GUIDE (additional reference):\n' + guide_text[:2000]
               if guide_text else '')
        )
    else:
        facts_block = 'REGIONAL FACTS:\n' + json.dumps(_facts_for_prompt(facts, intent), ensure_ascii=False)
    user_parts = [
        facts_block,
        f'RECOMMENDED ACTION: "{action_sentence or "(none - just inform)"}"',
        f'NEXT MONTH VERDICT: {verdict or "(not available)"}',
        f'INTENT: {intent}',
    ]
    if context_block:
        user_parts.append(context_block)
    if instruction:
        user_parts.append(instruction)
    user_parts.append(f'QUESTION: {question}')
    messages.append({'role': 'user', 'content': '\n\n'.join(user_parts)})
    return chat_completion(messages, max_tokens=220)


# --------------------------------------------------------------------------- #
# Orchestrator
# --------------------------------------------------------------------------- #
def _retrieval(question, lang, crop, region_id):
    """Retrieved reference context for this question, plus its source list.

    Retrieval is strictly additive: any failure returns an empty context so
    the answer is produced from the deterministic facts alone.
    """
    empty = ({'documents': [], 'data': [], 'numbers': [], 'signature': '',
              'dense': False, 'chunks': 0}, [])
    try:
        from . import retrieval
        if not retrieval.rag_config()['enabled']:
            return empty
        context = retrieval.gather(question, lang=lang, crop=crop,
                                   region=_resolve_region(region_id))
        return context, retrieval.sources_for(context)
    except Exception as exc:                       # noqa: BLE001
        logger.warning('assistant: retrieval skipped (%s: %s)', type(exc).__name__, exc)
        return empty


def _clarify(kind, lang, regions=None, question='', understood=None):
    """A deterministic clarifying question, or None."""
    try:
        text, options = nlu.clarification(kind, lang, regions=regions,
                                          question=question)
    except Exception as exc:                       # noqa: BLE001
        logger.warning('assistant: clarification failed (%s)', exc)
        return None, None
    if not text:
        return None, None
    # Keep whatever was understood: the next turn must not have to repeat the crop.
    understood = understood or {}
    understood_region = understood.get('region')
    region_name = (getattr(understood_region, 'name', None)
                   or understood.get('region_name'))
    return {
        'answer': text,
        'intent': 'clarification',
        'crop': understood.get('crop'),
        'region': region_name,
        'lang': lang,
        'from_cache': False,
        'engine': 'clarification',
        'engine_reason': f'asked for the {kind} before answering',
        'model': None,
        'rag': {'enabled': False, 'dense': False, 'documents': 0, 'data': 0},
        'sources': [],
        'suggestions': options,
        'clarification': {'kind': kind, 'options': options,
                          'understood_intent': understood.get('intent')},
        'details': {},
    }, options


# Data questions are always answered by code; a model only writes answers
# drawn from the documentation (platform guide, definitions, other questions
# whose retrieved passages are relevant enough).
LLM_INTENTS = ('website_guide', 'knowledge', 'freeform')


def _min_relevance(context):
    if context.get('dense'):
        return float(getattr(settings, 'ASSISTANT_MIN_RELEVANCE_DENSE', 0.55))
    return float(getattr(settings, 'ASSISTANT_MIN_RELEVANCE_LEXICAL', 0.25))


def _template_payload(lang, text, intent, reason, region_name=None, with_suggestions=False):
    """A deterministic reply that needs no facts (small talk, limits, errors)."""
    return {
        'answer': text, 'intent': intent, 'crop': None, 'region': region_name,
        'lang': lang, 'from_cache': False, 'engine': 'template', 'engine_reason': reason, 'model': None,
        'rag': {'enabled': False, 'dense': False, 'documents': 0, 'data': 0}, 'sources': [],
        'understood': {'crop': None, 'intent': intent, 'followup': False, 'inherited': {}},
        'facts': {}, 'details': {},
        **({'suggestions': suggestions(lang)} if with_suggestions else {}),
    }


def _out_of_scope(lang, region_name=None, reason='no data or documentation covers the question'):
    return _template_payload(lang, _loc(OUT_OF_SCOPE, lang), 'out_of_scope', reason, region_name,
                             with_suggestions=True)


# --------------------------------------------------------------------------- #
# Input hardening and edge cases: the assistant must answer, never crash
# --------------------------------------------------------------------------- #
MAX_QUESTION_CHARS = 600
MAX_HISTORY_TURNS = 12
_CONTROL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]')

THANKS_REPLY = (
    "You're welcome. Ask me whenever you need the weather, watering advice or the drought outlook.",
    "Avec plaisir. Posez-moi vos questions sur la météo, l'arrosage ou la sécheresse quand vous voulez.",
    'على الرحب والسعة. اسألني متى شئت عن الطقس أو السقي أو توقعات الجفاف.')
BYE_REPLY = (
    'Goodbye. Come back any time for the weather, watering or the drought outlook.',
    'Au revoir. Revenez quand vous voulez pour la météo, l’arrosage ou la sécheresse.',
    'إلى اللقاء. عد متى شئت لمعرفة الطقس أو السقي أو توقعات الجفاف.')
HORIZON_REPLY = (
    "I can't forecast that far ahead. The drought outlook covers up to 12 months and the weather "
    'forecast about 16 days. Ask me about one of those, or about the situation today.',
    'Je ne peux pas prévoir aussi loin. La prévision de sécheresse couvre jusqu’à 12 mois et la météo '
    'environ 16 jours. Interrogez-moi sur l’un de ces horizons ou sur la situation actuelle.',
    'لا أستطيع التنبؤ لمدة بعيدة كهذه. تغطي توقعات الجفاف حتى 12 شهراً والطقس نحو 16 يوماً. '
    'اسألني عن أحدهما أو عن الوضع الحالي.')
ERROR_REPLY = (
    'Sorry, something went wrong on my side. Please try again, or ask the question in another way.',
    'Désolé, un problème est survenu de mon côté. Réessayez ou reformulez votre question.',
    'عذراً، حدث خلل من جهتي. أعد المحاولة أو اطرح السؤال بصيغة أخرى.')

_THANKS = {nlu.normalize_text(w) for w in (
    'thanks', 'thank you', 'thank you very much', 'thx', 'ok', 'okay', 'great', 'perfect', 'nice',
    'merci', 'merci beaucoup', "d'accord", 'parfait', 'super',
    'شكرا', 'شكرا لك', 'شكرا جزيلا', 'تمام', 'حسنا')}
_BYE = {nlu.normalize_text(w) for w in (
    'bye', 'goodbye', 'see you', 'au revoir', 'a bientot', 'مع السلامة', 'وداعا')}
_HELP = {nlu.normalize_text(w) for w in (
    'help', 'menu', 'start', 'options', 'aide', 'aidez moi', 'مساعدة', 'ساعدني', 'ابدأ')}
_FAR_YEAR = re.compile(r'(?<!\d)(20[0-9]{2}|2[1-9][0-9]{2})(?!\d)')


def _as_text(value, limit=MAX_QUESTION_CHARS):
    if not isinstance(value, str):
        return ''
    return _CONTROL.sub(' ', value).strip()[:limit]


def _as_id(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = int(value) if not isinstance(value, float) or value.is_integer() else None
    except (TypeError, ValueError, OverflowError):
        return None
    return number if number is not None and 0 < number < 2 ** 31 else None


def _clean_history(history):
    turns = []
    for turn in history if isinstance(history, list) else []:
        if not isinstance(turn, dict):
            continue
        content = _as_text(turn.get('content'))
        if not content:
            continue
        role = turn.get('role')
        turns.append({'role': role if role in ('user', 'assistant') else 'user', 'content': content})
    return turns[-MAX_HISTORY_TURNS:]


def _clean_conversation(conversation):
    if not isinstance(conversation, dict):
        return None
    topics = conversation.get('farm_topics')
    return {
        'crop': _as_text(conversation.get('crop'), 40).lower() or None,
        'region_name': _as_text(conversation.get('region_name'), 80) or None,
        'intent': _as_text(conversation.get('intent'), 40) or None,
        'farm_topics': [t for t in topics if isinstance(t, str)][:10] if isinstance(topics, list) else None,
    }


def _small_talk(question, lang):
    """Thanks, goodbye and 'help' are not out-of-scope questions."""
    norm = nlu.normalize_text(question)
    if not norm:
        return _template_payload(lang, _loc(ORIENTATION['help'], lang), 'help', 'empty question', with_suggestions=True)
    if norm in _THANKS:
        return _template_payload(lang, _loc(THANKS_REPLY, lang), 'thanks', 'small talk', with_suggestions=True)
    if norm in _BYE:
        return _template_payload(lang, _loc(BYE_REPLY, lang), 'goodbye', 'small talk')
    if norm in _HELP:
        return _template_payload(lang, _loc(ORIENTATION['help'], lang), 'help', 'help request', with_suggestions=True)
    return None


def _beyond_horizon(question):
    """A year far in the future: say so instead of answering about today."""
    import datetime
    this_year = datetime.date.today().year
    return any(int(y) >= this_year + 2 for y in _FAR_YEAR.findall(question))


def _answer_question(question, region_id=None, crop=None, lang='en', use_llm=True,
                     history=None, conversation=None, farm=None):
    """Full pipeline: understanding -> facts -> rules -> grounded LLM.

    With `farm` (the asking farmer's own parcel), questions about the farm are
    answered first, by code, from the farm's data (services.farm_qa); the
    rest falls back to the farm's region and crop.
    """
    import hashlib

    detected = detect_language(question)
    if detected:
        lang = detected
    else:
        lang = lang if lang in LANGUAGES else 'en'
    if farm is not None:
        from . import farm_qa
        previous = (conversation or {}).get('farm_topics') or None
        answered = farm_qa.answer(question, farm, lang, previous_topics=previous)
        if answered:
            return answered
        region_id = region_id or farm.region_id
        crop = crop or farm.crop or None
    try:
        regions = list(Region.objects.all())
    except Exception:                              # noqa: BLE001
        regions = []
    understood = nlu.resolve(question, history=history, explicit=conversation,
                             region_id=region_id, crop=crop, regions=regions)
    crop = understood['crop']
    intent = understood['intent']
    if intent == 'knowledge' and not any(key in (question or '').lower() for key in KNOWLEDGE):
        # "what are the worst crops?" is not a definition: no glossary term, no definition
        # answer; it goes through the relevance gate like any other question.
        intent = 'freeform'
    if intent == 'freeform' and crop and len(nlu.tokenize(question)) <= 3:
        intent = 'crop_care'      # a bare crop name ("wheat") asks about that crop
    if understood['region'] is not None:
        region_id = understood['region'].id
    else:
        region_id = region_id

    context, sources = _retrieval(question, lang, crop, region_id)
    best_relevance = max([hit.get('relevance', 0.0)
                          for hit in context.get('documents') or []] or [0.0])
    if intent == 'freeform' and best_relevance < _min_relevance(context):
        # Nothing in the app's data or documentation covers it: say so, never guess.
        return _out_of_scope(lang, reason=f'best document relevance {best_relevance:.2f} below threshold')
    kind = nlu.needs_clarification(
        intent, region_id=region_id, parsed_region=understood['region'],
        history=history, regions=regions, best_relevance=best_relevance,
        enabled=bool(getattr(settings, 'ASSISTANT_CLARIFY', True)))
    if kind:
        payload, _ = _clarify(kind, lang, regions, question=question,
                              understood=understood)
        if payload:
            return payload

    facts = build_facts(region_id=region_id, crop=crop, question=question)
    rules = apply_rules(facts, intent, crop)
    summary = facts.get('summary') or {}
    region_name = facts.get('region')

    template = fallback_answer(facts, intent, rules, lang, question)
    model = resolve_model() if use_llm and intent in LLM_INTENTS else ''
    engine = 'llm' if model else 'template'
    digest = hashlib.md5(
        f'{intent}|{region_name}|{lang}|{model}|{data_signature(facts)}'
        f'|{context.get("signature", "")}'
        f'|{"|".join(sorted(hit["source"] for hit in sources))}'.encode(), usedforsecurity=False).hexdigest()

    key = f'{ENGINE_VERSION}:{engine}:{digest}'
    cached = cache.get(key)
    from_cache = cached is not None
    answer = cached
    reason = None
    no_answer = False
    extra = context.get('numbers') or None

    if answer is None:
        if engine == 'llm':
            text, _ = llm_answer(question, facts, rules, intent, lang, history,
                                 context=context)
            no_answer = bool(text and NO_ANSWER in text)
            if no_answer:
                reason = 'the model found no answer in the facts and documentation'
                text = None
            # Every number must come from the facts or the passages the model
            # was given (for guide answers, the platform guide too).
            allowed_extra = list(extra or [])
            if intent == 'website_guide':
                guide = _website_guide_context() + ' ' + _website_guide_answer(question, lang)
                allowed_extra += [float(t.replace(',', '.')) for t in _NUMBER_RE.findall(guide)]
            unverified = validate_numbers(text, facts, extra=allowed_extra) if text else []
            if text and unverified:
                # one repair attempt: tell the model which numbers were invented
                text, _ = llm_answer(question, facts, rules, intent, lang, history,
                                     repair_bad=unverified, context=context)
                unverified = validate_numbers(text, facts, extra=allowed_extra) if text else []
            if text and NO_ANSWER in text:
                reason, text, no_answer = 'the model found no answer in the facts and documentation', None, True
            if not text:
                reason = reason or 'LLM unavailable or call failed (see server log)'
            elif unverified:
                reason = f'LLM numbers not traceable to facts: {unverified[:5]}'
                logger.warning('assistant: rejected LLM answer - %s', reason)
            elif len(text.split()) < 6:
                reason = 'LLM reply too short to be useful'
                logger.warning('assistant: rejected LLM answer - %s', reason)
            else:
                answer = text
        if answer is None and no_answer and (intent == 'freeform' or (
                intent == 'website_guide' and not _website_guide_specific(question))):
            # the documentation does not cover it: say so (no generic overview instead)
            engine, answer = 'template', _loc(OUT_OF_SCOPE, lang)
            key = f'{ENGINE_VERSION}:template:{digest}'
        if answer is None:
            engine = 'template'
            key = f'{ENGINE_VERSION}:template:{digest}'
            cached_template = cache.get(key)
            from_cache = cached_template is not None
            answer = cached_template or template
        cache.set(key, answer, LLM_CACHE_TTL if engine == 'llm' else TPL_CACHE_TTL)

    answer = _tidy(answer)

    prob_pct = summary.get('probability_drought_next_month_pct')
    return {
        'answer': answer,
        'intent': intent,
        'crop': crop,
        'region': region_name,
        'lang': lang,
        'from_cache': from_cache,
        'engine': engine,
        'engine_reason': reason,
        'model': model or None,
        'rag': {
            'enabled': bool(context.get('chunks')),
            'dense': bool(context.get('dense')),
            'documents': len(context.get('documents') or []),
            'data': len(context.get('data') or []),
        },
        'sources': sources,
        'understood': {
            'crop': crop,
            'intent': intent,
            'followup': bool(understood.get('followup')),
            'inherited': understood.get('inherited') or {},
        },
        'facts': {
            'level': summary.get('risk_level'),
            'risk_score': summary.get('risk_score'),
            'prob_drought': (round(prob_pct / 100, 3) if prob_pct is not None else None),
            'action': rules.get('action'),
            'spei_3month': rules.get('spei_3month'),
            'risk_source': summary.get('risk_source'),
            'data_warnings': facts.get('data_warnings') or [],
        },
        'details': _json_safe(facts),
    }


# --------------------------------------------------------------------------- #
# Honest scope notes: say what the answer is about when it differs from the question
# --------------------------------------------------------------------------- #
CROP_NOTE = (
    'You asked about {asked}, but your farm grows {own}. The answer below is for your farm.',
    'Vous parlez de {asked}, mais votre parcelle cultive {own}. La réponse ci-dessous concerne votre parcelle.',
    'سألت عن {asked}، لكن ضيعتك تزرع {own}. الإجابة أدناه تخص ضيعتك.')
PLACE_NOTE = (
    'I have no data for {place}. This answer is for {region}.',
    'Je n’ai pas de données pour {place}. Cette réponse concerne {region}.',
    'ليست لدي بيانات عن {place}. هذه الإجابة تخص {region}.')
NO_DAILY_REGION_NOTE = (
    'I have no day-by-day forecast for a region: that is available for your own farm in the farmer '
    'space. Here is what I can say about the region:',
    'Je n’ai pas de prévision jour par jour pour une région : elle existe pour votre propre parcelle '
    'dans l’espace agriculteur. Voici ce que je peux dire de la région :',
    'ليست لدي توقعات يومية لمنطقة كاملة؛ فهي متاحة لضيعتك في فضاء الفلاح. وهذا ما أستطيع قوله عن المنطقة:')
SYMPTOM_REPLY = (
    'Yellow, wilting or spotted leaves have several possible causes. Check them in this order:\n'
    '1. Water: too little (dry soil, leaves droop in the afternoon) or too much (soaked soil, yellowing '
    'from the base of the plant).\n'
    '2. Nutrients: pale older leaves first often point to a nitrogen shortage.\n'
    '3. Pests and disease: look under the leaves for aphids, mites or other insects, and for spots or mould.\n'
    '4. Weather stress: heat, wind or frost in the last few days.\n'
    'Tell me the crop and what you see (spots, curling, insects) and I will narrow it down.',
    'Des feuilles jaunes, flétries ou tachées ont plusieurs causes possibles. Vérifiez dans cet ordre :\n'
    '1. L’eau : trop peu (sol sec, feuilles qui s’affaissent l’après-midi) ou trop (sol détrempé, '
    'jaunissement à la base de la plante).\n'
    '2. Les éléments nutritifs : des feuilles âgées pâles en premier évoquent souvent un manque d’azote.\n'
    '3. Ravageurs et maladies : regardez sous les feuilles (pucerons, acariens, autres insectes) et '
    'cherchez des taches ou des moisissures.\n'
    '4. Le stress climatique : chaleur, vent ou gel ces derniers jours.\n'
    'Dites-moi la culture et ce que vous voyez (taches, enroulement, insectes) et je préciserai.',
    'للأوراق الصفراء أو الذابلة أو المبقعة أسباب عدة محتملة. افحصها بهذا الترتيب:\n'
    '1. الماء: قليل جداً (تربة جافة وأوراق متدلية بعد الظهر) أو كثير جداً (تربة مشبعة واصفرار من قاعدة النبات).\n'
    '2. العناصر الغذائية: شحوب الأوراق القديمة أولاً يدل غالباً على نقص النيتروجين.\n'
    '3. الآفات والأمراض: انظر تحت الأوراق بحثاً عن المن أو العناكب أو حشرات أخرى، وعن بقع أو عفن.\n'
    '4. إجهاد الطقس: حرارة أو رياح أو صقيع في الأيام الأخيرة.\n'
    'أخبرني بالمحصول وما تراه (بقع، التفاف، حشرات) وسأحدد السبب أكثر.')
_SYMPTOM_WORDS = {nlu.normalize_text(w) for w in (
    'yellow', 'yellowing', 'yellowed', 'wilting', 'wilted', 'wilt', 'curling', 'curled', 'spots', 'spotted',
    'rotting', 'rotten', 'dying', 'withered', 'jaune', 'jaunes', 'jaunissent', 'jaunissement', 'fane',
    'fanent', 'flétri', 'flétries', 'tache', 'taches', 'tachées', 'pourrissent', 'meurent',
    'اصفرار', 'تصفر', 'اصفرت', 'صفراء', 'ذبول', 'ذابلة', 'ذابل', 'بقع', 'تجعد', 'تعفن', 'تموت')}
_NOT_PLACES = {nlu.normalize_text(w) for w in (
    'january', 'february', 'march', 'april', 'may', 'june', 'july', 'august', 'september', 'october',
    'november', 'december', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday',
    'janvier', 'fevrier', 'mars', 'avril', 'mai', 'juin', 'juillet', 'aout', 'septembre', 'octobre',
    'novembre', 'decembre', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi', 'dimanche',
    'tunisia', 'tunisie', 'africa', 'afrique', 'english', 'french', 'arabic', 'francais', 'arabe',
    'spei', 'chirps', 'ichkeul')}
_PLACE_PATTERN = re.compile(r"(?:\b(?:in|at|for|near|around|à|a|en|pour|dans|sur)\s+)([A-ZÀ-Ý][\w'-]{2,})")
_TODAY_WORDS = {nlu.normalize_text(w) for w in (
    'tomorrow', 'tonight', 'today', 'demain', 'ce soir', 'aujourd hui', 'غدا', 'بكرة', 'اليوم')}


def _is_symptom_question(question):
    return bool(set(nlu.normalize_text(question).split()) & _SYMPTOM_WORDS)


def _unknown_place(question, farm, region_names):
    """A capitalised place after a preposition that is not one of our regions ("drought in Atlantis")."""
    own = {nlu.normalize_text(n) for n in region_names}
    if farm is not None and farm.region_id:
        own.add(nlu.normalize_text(getattr(farm.region, 'name', '') or ''))
    for place in _PLACE_PATTERN.findall(question):
        norm = nlu.normalize_text(place)
        if norm and norm not in own and norm not in _NOT_PLACES and nlu.match_crop(place) is None:
            return place
    return None


def _scope_notes(question, lang, farm, payload, region_names):
    """Lines to put before an answer when it is about something other than what was asked."""
    notes = []
    if payload.get('intent') in ('clarification', 'out_of_scope', 'error', 'out_of_horizon', 'thanks', 'goodbye', 'help'):
        return notes
    asked = nlu.match_crop(question)
    if farm is not None and farm.crop and asked and asked != farm.crop:
        from . import farm_qa
        notes.append(_loc(CROP_NOTE, lang).format(asked=farm_qa.crop_name(asked, lang).lower(),
                                                  own=farm_qa.crop_name(farm.crop, lang).lower()))
    region = payload.get('region')
    if region:
        place = _unknown_place(question, farm, region_names)
        if place:
            notes.append(_loc(PLACE_NOTE, lang).format(place=place, region=region))
    if (farm is None and payload.get('intent') == 'rainfall'
            and set(nlu.normalize_text(question).split()) & _TODAY_WORDS):
        notes.append(_loc(NO_DAILY_REGION_NOTE, lang))
    return notes



def answer_question(question, region_id=None, crop=None, lang='en', use_llm=True,
                    history=None, conversation=None, farm=None):
    """The assistant's public entry point: always returns an answer, never raises.

    Inputs are cleaned first (types, length, control characters); small talk
    and out-of-range horizons get a direct reply; anything unexpected inside
    the pipeline is logged and turned into a polite message.
    """
    question = _as_text(question)
    lang = lang.strip().lower().split('-')[0] if isinstance(lang, str) else 'en'
    lang = lang if lang in LANGUAGES else 'en'
    detected = detect_language(question)
    if detected:
        lang = detected
    try:
        quick = _small_talk(question, lang)
        if quick:
            return quick
        if _beyond_horizon(question):
            return _template_payload(lang, _loc(HORIZON_REPLY, lang), 'out_of_horizon',
                                     'asked about a date beyond the forecast horizon', with_suggestions=True)
        if _is_symptom_question(question):
            text = _loc(SYMPTOM_REPLY, lang)
            if farm is not None:
                from . import farm_qa
                soil = farm_qa.answer('soil water', farm, lang)
                if soil and soil.get('answer'):
                    text += '\n\n' + soil['answer']
            return _template_payload(lang, text, 'symptoms', 'checklist for leaf symptoms', with_suggestions=True)
        payload = _answer_question(
            question, region_id=_as_id(region_id), crop=_as_text(crop, 40).lower() or None, lang=lang,
            use_llm=bool(use_llm), history=_clean_history(history),
            conversation=_clean_conversation(conversation), farm=farm)
        try:
            names = [r.name for r in Region.objects.all() if r.name]
            notes = _scope_notes(question, lang, farm, payload, names)
        except Exception:                              # noqa: BLE001  (a note is optional)
            logger.exception('assistant: scope note failed')
            notes = []
        if notes:
            payload['answer'] = '\n'.join(notes) + '\n\n' + payload['answer']
        return payload
    except Exception:                                  # noqa: BLE001
        logger.exception('assistant: unexpected failure on %r', question[:80])
        return _template_payload(lang, _loc(ERROR_REPLY, lang), 'error', 'internal error (see server log)',
                                 with_suggestions=True)


def prewarm_answers():
    """Pre-generate the common answers (called by the monthly task)."""
    langs = ['en', 'fr', 'ar']
    questions = {
        'irrigation': 'When should I irrigate?',
        'planting': 'What should I plant this season?',
        'drought_status': 'Is drought expected next month?',
        'water_reduction': 'How can I save water?',
        'crop_care': 'How do I care for my crops?',
    }
    count = 0
    for region in Region.objects.filter(latitude__isnull=False):
        for lang in langs:
            for question in questions.values():
                try:
                    answer_question(question, region_id=region.id, lang=lang,
                                    use_llm=True)
                    count += 1
                except Exception as exc:               # noqa: BLE001
                    logger.warning('assistant: prewarm failed for %s/%s (%s)',
                                   region.name, lang, exc)
    return count


def suggestions(lang='en'):
    S = {
        'en': ['What features does this platform have?',
               'Where can I find the drought risk map?',
               'How do I upload or export data?',
               'Is drought expected next month?',
               'When should I irrigate?'],
        'fr': ['Que puis-je faire sur cette plateforme ?',
               'Où trouver la carte du risque ?',
               'Comment importer ou exporter des données ?',
               'Une sécheresse est-elle prévue le mois prochain ?',
               'Quand dois-je irriguer ?'],
        'ar': ['ما هي ميزات هذه المنصة؟',
               'أين أجد خريطة مخاطر الجفاف؟',
               'كيف أقوم برفع أو تصدير البيانات؟',
               'هل يُتوقع جفاف الشهر القادم؟',
               'متى يجب أن أسقي؟'],
    }
    return S.get(lang, S['en'])












