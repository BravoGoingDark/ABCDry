"""Targeted DAST probes against LOCAL servers only.

  python probes.py <https_like_base 8765> <http_cookie_base 8766> <live-ids.json> <out.json>

8765 runs with production cookie flags (Secure), 8766 with plain-HTTP cookies so
a scripted session can sign in. Each probe records what it saw and a verdict:
'pass', 'finding' or 'info'. Nothing here is sent to any non-local host.
"""
import json
import re
import sys
import time
from urllib.parse import urlparse

import requests

sys.path.insert(0, __file__.rsplit('dast', 1)[0])
from qa_seed import QA_PASSWORD  # noqa: E402  (test password of the private QA cluster)

PROD, HTTP, IDS_FILE, OUT = sys.argv[1:5]
for b in (PROD, HTTP):
    assert urlparse(b).hostname in ('127.0.0.1', 'localhost'), 'local servers only'
IDS = json.load(open(IDS_FILE, encoding='utf-8'))
results = []


def record(name, verdict, **seen):
    results.append({'probe': name, 'verdict': verdict, **seen})
    print(f'{verdict:8s} {name}: {json.dumps(seen)[:220]}')


def login(base, username):
    s = requests.Session()
    page = s.get(base + '/login/')
    tok = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.text)
    r = s.post(base + '/login/', data={'username': username, 'password': QA_PASSWORD,
                                       'csrfmiddlewaretoken': tok.group(1) if tok else ''},
               headers={'Referer': base + '/login/'}, allow_redirects=False)
    return s, r


# 1. security headers (production-like instance)
WANT = ['Strict-Transport-Security', 'Content-Security-Policy', 'X-Frame-Options', 'X-Content-Type-Options',
        'Referrer-Policy', 'Cross-Origin-Opener-Policy', 'Permissions-Policy']
for path in ('/login/', '/farmer/api/auth/login/'):
    r = requests.get(PROD + path) if path == '/login/' else requests.post(PROD + path, json={})
    present = {h: r.headers.get(h) for h in WANT}
    missing = [h for h, v in present.items() if v is None]
    record(f'security headers {path}', 'finding' if missing else 'pass', present=present, missing=missing)
r = requests.get(PROD + '/login/')
cookies = [c.strip() for c in r.raw.headers.get_all('Set-Cookie')] if hasattr(r.raw.headers, 'get_all') else []
flags = [{'cookie': c.split('=')[0], 'secure': 'secure' in c.lower(), 'httponly': 'httponly' in c.lower(),
          'samesite': (re.search(r'samesite=(\w+)', c, re.I) or [None, None])[1]} for c in cookies]
record('cookie flags (8765)', 'pass' if all(f['secure'] for f in flags) else 'finding', cookies=flags)
s, r = login(HTTP, 'qa_viewer')
sess = [c for c in s.cookies if c.name == 'sessionid']
record('session cookie HttpOnly', 'pass' if sess and sess[0].has_nonstandard_attr('HttpOnly') else 'info',
       note='checked on the HTTP-cookie instance', found=bool(sess))

# 2. session fixation: id changes at login
s = requests.Session()
s.get(HTTP + '/login/')
s.cookies.set('sessionid', 'attackerchosen00000000000000000000', domain='127.0.0.1')
page = s.get(HTTP + '/login/')
tok = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.text).group(1)
s.post(HTTP + '/login/', data={'username': 'qa_viewer', 'password': QA_PASSWORD, 'csrfmiddlewaretoken': tok},
       headers={'Referer': HTTP + '/login/'}, allow_redirects=False)
new_id = s.cookies.get('sessionid', domain='127.0.0.1')
record('session fixation', 'pass' if new_id and new_id != 'attackerchosen00000000000000000000' else 'finding',
       rotated=new_id != 'attackerchosen00000000000000000000')

# 3. CSRF enforcement on session-authenticated writes
viewer, _ = login(HTTP, 'qa_superadmin')
r = viewer.post(HTTP + '/api/submit-metrics/', json={'metric_type': 'climate'})
record('CSRF on /api/submit-metrics/ (no token)', 'pass' if r.status_code == 403 else 'finding', status=r.status_code)
r = viewer.post(HTTP + '/metrics/delete-all/', data={})
record('CSRF on /metrics/delete-all/ (no token)', 'pass' if r.status_code == 403 else 'finding', status=r.status_code)
r = requests.post(HTTP + '/login/', data={'username': 'x', 'password': 'y'})
record('CSRF on /login/ (no token)', 'pass' if r.status_code == 403 else 'finding', status=r.status_code)

# 4. open redirect after login
for nxt in ('https://evil.example/', '//evil.example/', '/\\evil.example/', 'https:evil.example'):
    s = requests.Session()
    page = s.get(HTTP + '/login/', params={'next': nxt})
    tok = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.text).group(1)
    r = s.post(HTTP + '/login/?next=' + requests.utils.quote(nxt, safe=''), data={
        'username': 'qa_viewer', 'password': QA_PASSWORD, 'csrfmiddlewaretoken': tok, 'next': nxt},
        headers={'Referer': HTTP + '/login/'}, allow_redirects=False)
    loc = r.headers.get('Location', '')
    host = urlparse(loc).hostname if loc.startswith(('http', '//')) else None
    record(f'open redirect next={nxt}', 'finding' if host and host not in ('127.0.0.1', 'localhost') else 'pass',
           status=r.status_code, location=loc)
r = requests.get(HTTP + '/i18n/setlang/', params={'language': 'fr', 'next': 'https://evil.example/'},
                 allow_redirects=False)
record('open redirect /i18n/setlang/', 'finding' if 'evil.example' in r.headers.get('Location', '') else 'pass',
       status=r.status_code, location=r.headers.get('Location'))

# 5. brute force: no throttling?
for path, kind in (('/login/', 'form'), ('/farmer/api/auth/login/', 'json')):
    codes, t0 = [], time.time()
    s = requests.Session()
    for i in range(30):
        if kind == 'form':
            page = s.get(HTTP + path)
            tok = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.text).group(1)
            r = s.post(HTTP + path, data={'username': 'qa_farmer', 'password': f'wrong-{i}',
                                          'csrfmiddlewaretoken': tok}, headers={'Referer': HTTP + path})
        else:
            r = s.post(HTTP + path, json={'username': 'qa_farmer', 'password': f'wrong-{i}'})
        codes.append(r.status_code)
    throttled = any(c == 429 for c in codes)
    # after 30 failures, can the right password still sign in immediately?
    if kind == 'json':
        ok = requests.post(HTTP + path, json={'username': 'qa_farmer', 'password': QA_PASSWORD}).status_code
    else:
        ok = login(HTTP, 'qa_farmer')[1].status_code
    record(f'brute-force throttling {path}', 'pass' if throttled else 'finding', attempts=30,
           secs=round(time.time() - t0, 1), statuses=sorted(set(codes)), throttled=throttled,
           correct_password_after=ok)

# 6. user enumeration on the app login (qa_farmer is locked by probe 5, so
#    compare a user that is not locked; then check the lockout itself does not
#    reveal existence: an unknown name must lock the same way)
a = requests.post(HTTP + '/farmer/api/auth/login/', json={'username': 'qa_farmer2', 'password': 'nope'})
b = requests.post(HTTP + '/farmer/api/auth/login/', json={'username': 'no_such_user_x', 'password': 'nope'})
record('user enumeration (app login)', 'pass' if (a.status_code, a.text) == (b.status_code, b.text) else 'finding',
       existing=[a.status_code, a.text[:60]], missing=[b.status_code, b.text[:60]])
ghost = f'no_such_user_{int(time.time())}'
codes = [requests.post(HTTP + '/farmer/api/auth/login/', json={'username': ghost, 'password': 'nope'}).status_code
         for _ in range(11)]
record('lockout also applies to unknown usernames', 'pass' if codes[-1] == 429 else 'finding', statuses=codes)

# 7. injection reflections and SQL errors
viewer, _ = login(HTTP, 'qa_viewer')
farmer = requests.Session()
farmer.headers['Authorization'] = f"Token {IDS['tokens']['farmer']}"
SQLI = ["1'", "1 OR 1=1", "1;SELECT pg_sleep(3)--", "' UNION SELECT NULL--"]
XSS = '<script>alert(91731)</script>'
targets = [(viewer, '/api/historical/observations/', 'region'), (viewer, '/api/sensors/1/history/', 'days'),
           (viewer, '/analysis/calculations/data/', 'region'), (viewer, '/metrics/browser/', 'q'),
           (viewer, '/api/resolve-region/', 'lat'), (farmer, f"/farmer/api/farms/{IDS['farm']}/advice/", 'month'),
           (farmer, f"/farmer/api/farms/{IDS['farm']}/crop-plan/", 'crop')]
for sess, path, param in targets:
    worst = []
    for v in SQLI + [XSS]:
        t0 = time.time()
        r = sess.get(HTTP + path, params={param: v, 'metric_type': 'soil'})
        dt = time.time() - t0
        body = r.text
        sql_err = re.search(r'(syntax error at or near|psycopg|ProgrammingError|unterminated quoted)', body)
        reflected = v == XSS and XSS in body
        if r.status_code >= 500 or sql_err or reflected or dt > 2.5:
            worst.append({'value': v, 'status': r.status_code, 'secs': round(dt, 2),
                          'sql_error': bool(sql_err), 'xss_reflected': reflected})
    record(f'injection {path}?{param}', 'finding' if worst else 'pass', problems=worst)

# 8. Host header, methods, sensitive files, debug pages
r = requests.get(PROD + '/login/', headers={'Host': 'evil.example'})
record('Host header injection', 'pass' if r.status_code == 400 else 'finding', status=r.status_code)
r = requests.request('TRACE', PROD + '/login/')
record('TRACE method', 'pass' if r.status_code in (400, 405, 501) else 'finding', status=r.status_code)
for path in ('/.env', '/.env.production', '/db.sqlite3', '/.git/config', '/static/../manage.py',
             '/static/%2e%2e/manage.py', '/requirements.txt', '/admin/../.env'):
    r = requests.get(PROD + path, allow_redirects=False)
    leak = r.status_code == 200 and len(r.content) > 0
    record(f'sensitive file {path}', 'finding' if leak else 'pass', status=r.status_code)
r = requests.get(PROD + '/no-such-page-xyz/', allow_redirects=False)
record('debug page on 404', 'finding' if 'Traceback' in r.text or 'URLconf' in r.text else 'pass',
       status=r.status_code)
r = farmer.get(HTTP + '/farmer/api/me/', params={'token': IDS['tokens']['farmer']}, headers={'Authorization': ''})
record('token accepted in query string', 'finding' if r.status_code == 200 else 'pass', status=r.status_code)
r = requests.get(HTTP + '/farmer/api/me/', headers={'Authorization': 'Token ' + 'a' * 40})
record('forged token', 'pass' if r.status_code == 401 else 'finding', status=r.status_code)

# 9. CORS
r = requests.get(PROD + '/farmer/api/me/', headers={'Origin': 'https://evil.example',
                                                     'Authorization': f"Token {IDS['tokens']['farmer']}"})
acao = r.headers.get('Access-Control-Allow-Origin')
record('CORS for a foreign origin', 'finding' if acao in ('*', 'https://evil.example') else 'pass',
       allow_origin=acao, allow_credentials=r.headers.get('Access-Control-Allow-Credentials'))

json.dump(results, open(OUT, 'w', encoding='utf-8'), indent=1)
print('findings', sum(r['verdict'] == 'finding' for r in results), 'of', len(results))
