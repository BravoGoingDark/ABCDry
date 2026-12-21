"""Endpoint x role sweep (security / interoperability).

1. GET every URL pattern Django knows (app + i18n + Django admin) as each of
   6 roles and check the status against the access policy, that nothing
   answers 5xx, and that no GET changes the database.
2. Send the mutating requests (POST / PUT / PATCH / DELETE) as roles that must
   not be able to make them, with superadmin as the positive control proving
   each probe payload really works.

Writes artifacts/role_matrix.csv and artifacts/role_sweep.json.
"""
import csv
import json
import re

import pytest
from django.db import transaction
from django.test import Client
from django.urls import URLPattern, URLResolver, get_resolver

ROLES = ('anonymous', 'viewer', 'subadmin', 'superadmin', 'farmer', 'farmer_token')

# Routes anyone may open without logging in (exact paths after sampling).
PUBLIC_OK = {
    '/', '/login/', '/signup/', '/accounts/login/', '/logout/', '/i18n/setlang/',
    '/farmer/manifest.webmanifest', '/farmer/sw.js', '/admin/login/',
}
PUBLIC_PREFIXES = ('/api/tiles/', '/static/')
# Public on purpose (exact_exempt in LoginRequiredMiddleware): regional drought
# outlook and live weather for the landing page. Reported as information.
PUBLIC_DATA = {'/api/drought-prediction/', '/api/live-metrics/'}
# Admin pages viewer / subadmin may open by design (admin_farms docstring:
# read-only farm list, subadmins see their region only). Reported as information.
STAFF_READ_OK = {'/manage/farms/'}
# Exempted in LoginRequiredMiddleware but carrying data: flagged, not "public".
FARMER_PREFIXES = ('/farmer/', '/assistant/chat/', '/logout/', '/i18n/', '/api/tiles/')
TOKEN_PREFIXES = ('/farmer/api/', '/assistant/chat/')


def iter_routes(patterns=None, prefix=''):
    patterns = get_resolver().url_patterns if patterns is None else patterns
    for p in patterns:
        if isinstance(p, URLResolver):
            yield from iter_routes(p.url_patterns, prefix + str(p.pattern))
        elif isinstance(p, URLPattern):
            yield prefix + str(p.pattern), p


def sample(route, ids):
    """Turn 'farmer/api/farms/<int:farm_id>/' into a concrete path."""
    if '(?P<url>.*)' in route:          # admin catch-all
        return None
    path = route.lstrip('^').rstrip('$').replace('\\', '')
    path = re.sub(r'\(\?P<app_label>[^)]*\)', 'dashboard', path)
    values = {
        'farm_id': ids['farm'], 'activity_id': ids['activity'], 'user_id': ids['users']['viewer'],
        'metric_type': 'soil', 'index': 'ndvi', 'z': 6, 'x': 33, 'y': 25,
        'object_id': 1, 'content_type_id': 1,
    }

    def fill(m):
        name = m.group(2)
        if name == 'pk':
            return str(ids['sensor'] if route.startswith('api/sensors') else ids['soil'])
        return str(values.get(name, 1))
    path = re.sub(r'<(?:(\w+):)?(\w+)>', fill, path)
    return '/' + path


def make_client(role, ids):
    from django.contrib.auth.models import User
    # raise_request_exception=False: a crashing view is recorded as a 500
    # like a real server would answer, instead of aborting the sweep.
    if role == 'anonymous':
        return Client(raise_request_exception=False)
    if role == 'farmer_token':
        return Client(HTTP_AUTHORIZATION=f"Token {ids['tokens']['farmer']}", raise_request_exception=False)
    c = Client(raise_request_exception=False)
    c.force_login(User.objects.get(pk=ids['users'][role]))
    return c


def fingerprint():
    from django.contrib.auth.models import User
    from dashboard.models import (ClimateMetrics, Farm, FarmActivity, Sensor, SoilMetrics, UserProfile)
    return (User.objects.count(), Farm.objects.count(), FarmActivity.objects.count(),
            Sensor.objects.filter(is_active=True).count(), SoilMetrics.objects.count(),
            ClimateMetrics.objects.count(),
            tuple(UserProfile.objects.order_by('pk').values_list('role', flat=True)))


def classify(resp):
    code = resp.status_code
    loc = resp.get('Location', '') if code in (301, 302, 303, 307, 308) else ''
    if code in (502, 503, 504):
        # The sweep runs with outbound network blocked: an upstream (Open-Meteo,
        # Earth Engine) being unreachable must give a clean 502/503, not a 500.
        return 'upstream-unavailable'
    if code >= 500:
        return 'error'
    if 200 <= code < 300:
        return 'ok'
    if loc:
        if loc.startswith('/login/') or loc.startswith('/admin/login/'):
            return 'redirect-login'
        if loc.startswith('/farmer/'):
            return 'redirect-farmer'
        return 'redirect-other'
    if code in (401, 403):
        return 'denied'
    if code == 404:
        return 'not-found'
    if code == 405:
        return 'method'
    return f'http-{code}'


def violations_for(role, path, outcome):
    """Access-policy rules; returns a list of human-readable violations."""
    out = []
    if outcome == 'error':
        out.append('5xx')
    public = path in PUBLIC_OK or path in PUBLIC_DATA or path.startswith(PUBLIC_PREFIXES)
    if role == 'anonymous' and outcome == 'ok' and not public:
        out.append('anonymous can read a non-public route')
    if role == 'farmer' and outcome == 'ok' and not (path.startswith(FARMER_PREFIXES) or public):
        out.append('farmer escapes the farmer space')
    if role == 'farmer_token' and outcome == 'ok' and not (path.startswith(TOKEN_PREFIXES) or public):
        out.append('token accepted outside the farmer API')
    if role in ('viewer', 'subadmin', 'farmer') and outcome == 'ok' and (
            (path.startswith('/manage/') and not (role != 'farmer' and path in STAFF_READ_OK))
            or (path.startswith('/admin/') and path != '/admin/login/')):
        out.append('non-admin reaches an admin page')
    return out


@pytest.mark.django_db
def test_get_sweep(seeded, artifacts_dir):
    ids = seeded
    routes = [(r, p, sample(r, ids)) for r, p in iter_routes()]
    routes = [(r, p, s) for r, p, s in routes if s is not None]
    # logout routes last: they end the session they are called with
    routes.sort(key=lambda t: 'logout' in t[2])
    rows, problems, side_effects = [], [], []
    for role in ROLES:
        client = make_client(role, ids)
        for route, pattern, path in routes:
            before = fingerprint()
            with transaction.atomic():
                resp = client.get(path, HTTP_ACCEPT_LANGUAGE='en')
                after = fingerprint()
                transaction.set_rollback(True)
            outcome = classify(resp)
            rule = violations_for(role, path, outcome)
            if after != before:
                side_effects.append({'role': role, 'path': path, 'before': before, 'after': after})
                rule.append('GET changed the database')
            rows.append({'role': role, 'route': route, 'path': path, 'name': pattern.name or '',
                         'status': resp.status_code, 'outcome': outcome, 'violations': '; '.join(rule)})
            problems += [{'role': role, 'path': path, 'status': resp.status_code, 'rule': v} for v in rule]

    with open(artifacts_dir / 'role_matrix.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    summary = {
        'routes': len(routes), 'roles': len(ROLES), 'requests': len(rows),
        'by_outcome': {}, 'problems': problems, 'side_effects': side_effects,
    }
    for r in rows:
        key = f"{r['role']}:{r['outcome']}"
        summary['by_outcome'][key] = summary['by_outcome'].get(key, 0) + 1
    (artifacts_dir / 'role_sweep.json').write_text(json.dumps(summary, indent=1, default=str), encoding='utf-8')
    assert not problems, f'{len(problems)} policy violations, first: {problems[:10]}'


# ------------------------------------------------------------------ mutations
def _probes(ids):
    from django.contrib.auth.models import User
    from dashboard.models import ClimateMetrics, Farm, Sensor, SoilMetrics
    viewer = ids['users']['viewer']
    # Targets sit in the region the subadmin is NOT assigned to.
    sensor, soil = ids['sensor_other'], ids['soil_other']
    climate = {'metric_type': 'climate', 'region_id': ids['other_region'], 'year_id': ids['year'],
               'measurement_date': '2025-07-02', 'rainfall_mm': 3.3, 'latitude': 36.8, 'longitude': 10.18}
    n_climate = ClimateMetrics.objects.count
    return [
        # (label, method, path, body, kind, changed?)
        ('create sensor', 'post', '/api/ingest/', {'name': 'qa-new', 'latitude': 37.1, 'longitude': 9.6}, 'json',
         lambda: Sensor.objects.filter(name='qa-new').exists()),
        ('edit sensor', 'put', f'/api/sensors/{sensor}/edit/', {'name': 'qa-renamed'}, 'json',
         lambda: Sensor.objects.filter(pk=sensor, name='qa-renamed').exists()),
        ('delete sensor', 'delete', f'/api/sensors/{sensor}/delete/', None, 'json',
         lambda: not Sensor.objects.get(pk=sensor).is_active),
        ('submit climate row', 'post', '/api/submit-metrics/', climate, 'json',
         (lambda base: (lambda: n_climate() > base))(n_climate())),
        ('delete metric row', 'post', f'/metrics/soil/{soil}/delete/', {}, 'form',
         lambda: not SoilMetrics.objects.filter(pk=soil).exists()),
        ('delete metric table', 'post', '/metrics/soil/delete-table/', {}, 'form',
         lambda: not SoilMetrics.objects.filter(pk=soil).exists()),
        ('delete all metrics', 'post', '/metrics/delete-all/', {}, 'form',
         lambda: not SoilMetrics.objects.filter(pk=soil).exists()),
        ('promote user', 'post', f'/manage/users/{viewer}/edit/', {'role': 'superadmin', 'is_active': 'on'}, 'form',
         lambda: User.objects.get(pk=viewer).profile.role == 'superadmin'),
        ('delete user', 'post', f'/manage/users/{viewer}/delete/', {}, 'form',
         lambda: not User.objects.filter(pk=viewer).exists()),
        ("read another farmer's farm", 'get', f"/farmer/api/farms/{ids['farm2']}/", None, 'json',
         None),
        ("rename another farmer's farm", 'patch', f"/farmer/api/farms/{ids['farm2']}/", {'name': 'pwned'}, 'json',
         lambda: Farm.objects.filter(pk=ids['farm2'], name='pwned').exists()),
        ("delete another farmer's farm", 'delete', f"/farmer/api/farms/{ids['farm2']}/", None, 'json',
         lambda: not Farm.objects.filter(pk=ids['farm2']).exists()),
    ]


# Who must be refused for each probe (superadmin is the positive control).
FORBIDDEN = {
    'create sensor': ('anonymous', 'viewer', 'farmer', 'farmer_token'),
    'edit sensor': ('anonymous', 'viewer', 'subadmin', 'farmer', 'farmer_token'),
    'delete sensor': ('anonymous', 'viewer', 'subadmin', 'farmer', 'farmer_token'),
    'submit climate row': ('anonymous', 'viewer', 'subadmin', 'farmer', 'farmer_token'),
    'delete metric row': ('anonymous', 'viewer', 'subadmin', 'farmer', 'farmer_token'),
    'delete metric table': ('anonymous', 'viewer', 'subadmin', 'farmer', 'farmer_token'),
    'delete all metrics': ('anonymous', 'viewer', 'subadmin', 'farmer', 'farmer_token'),
    'promote user': ('anonymous', 'viewer', 'subadmin', 'farmer', 'farmer_token'),
    'delete user': ('anonymous', 'viewer', 'subadmin', 'farmer', 'farmer_token'),
    "read another farmer's farm": ('anonymous', 'viewer', 'subadmin', 'farmer', 'farmer_token'),
    "rename another farmer's farm": ('anonymous', 'viewer', 'subadmin', 'farmer', 'farmer_token'),
    "delete another farmer's farm": ('anonymous', 'viewer', 'subadmin', 'farmer', 'farmer_token'),
}


@pytest.mark.django_db
def test_mutation_authorization(seeded, artifacts_dir):
    ids = seeded
    results, problems = [], []
    for role in ROLES:
        for label, method, path, body, kind, changed in _probes(ids):
            client = make_client(role, ids)
            with transaction.atomic():
                kwargs = {}
                if body is not None:
                    kwargs = ({'data': json.dumps(body), 'content_type': 'application/json'} if kind == 'json'
                              else {'data': body})
                resp = getattr(client, method)(path, **kwargs)
                did_change = bool(changed()) if changed else (resp.status_code == 200)
                transaction.set_rollback(True)
            must_refuse = role in FORBIDDEN[label]
            body_text = resp.content[:200].decode('utf-8', 'replace') if resp.get(
                'Content-Type', '').startswith('application/json') else ''
            results.append({'probe': label, 'role': role, 'status': resp.status_code,
                            'changed': did_change, 'must_refuse': must_refuse, 'body': body_text})
            if must_refuse and did_change:
                problems.append(f'{role} could {label} ({method.upper()} {path} -> {resp.status_code})')
            if resp.status_code >= 500:
                problems.append(f'{role} {label}: HTTP {resp.status_code}')
    controls = {r['probe']: r['changed'] for r in results if r['role'] == 'superadmin'}
    (artifacts_dir / 'mutation_authz.json').write_text(
        json.dumps({'results': results, 'problems': problems, 'superadmin_control': controls}, indent=1),
        encoding='utf-8')
    assert not problems, '\n'.join(problems)
