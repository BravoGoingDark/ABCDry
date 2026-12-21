"""Phone-size E2E + accessibility crawl of a LOCAL server (Playwright + axe-core).

  python run_screens.py <base_url> <role_matrix.csv> <out_dir>

For every role, signs in through the real login form, then opens every HTML
page the role sweep found it may open (plus the farmer space tabs) in a
375x812 touch viewport, and records per screen:
  HTTP status, uncaught JS errors, console errors, failed local requests,
  horizontal overflow (content wider than the phone), axe-core violations
  (WCAG 2.0/2.1 A + AA) by impact, load time, and a screenshot.

Only the local server and public static-asset CDNs the pages themselves
reference (fonts, Tailwind, jsDelivr, googleusercontent images) are allowed;
every other external request is blocked and listed.
"""
import csv
import json
import os
import sys
import time
from urllib.parse import urlparse

from axe_playwright_python.sync_playwright import Axe
from playwright.sync_api import sync_playwright

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from qa_seed import QA_PASSWORD  # noqa: E402  (test password of the private QA cluster)

BASE, MATRIX, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
LOCAL = urlparse(BASE).hostname
ASSET_HOSTS = ('fonts.googleapis.com', 'fonts.gstatic.com', 'cdn.tailwindcss.com', 'cdn.jsdelivr.net',
               'lh3.googleusercontent.com')
USERS = {'viewer': 'qa_viewer', 'subadmin': 'qa_subadmin', 'superadmin': 'qa_superadmin', 'farmer': 'qa_farmer'}
FARMER_TABS = ('overview', 'irrigation', 'plan', 'advice', 'weather')
SKIP = ('/logout/', '/farmer/sw.js', '/farmer/manifest.webmanifest', '/i18n/')
PHONE = dict(viewport={'width': 375, 'height': 812}, device_scale_factor=2, is_mobile=True, has_touch=True,
             user_agent='Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) '
                        'Chrome/140.0 Mobile Safari/537.36', locale='en-US')
# Other device profiles (compatibility pass): QA_VIEWPORT=WIDTHxHEIGHT; widths of
# 768 and up are treated as desktop / tablet (no mobile emulation).
if os.environ.get('QA_VIEWPORT'):
    _w, _h = (int(x) for x in os.environ['QA_VIEWPORT'].lower().split('x'))
    PHONE['viewport'] = {'width': _w, 'height': _h}
    if _w >= 768:
        PHONE.update(is_mobile=False, has_touch=False, device_scale_factor=1)
        PHONE.pop('user_agent')
ROLES = tuple(os.environ.get('QA_ROLES', 'anonymous,viewer,subadmin,superadmin,farmer').split(','))
SKIP_AXE = os.environ.get('QA_SKIP_AXE') == '1'


def screens_for(role):
    rows = list(csv.DictReader(open(MATRIX, encoding='utf-8')))
    paths = []
    for r in rows:
        p = r['path']
        if r['role'] != role or r['outcome'] != 'ok' or p.startswith(SKIP):
            continue
        if p.startswith(('/api/', '/farmer/api/', '/static/', '/assistant/chat/')) or p.endswith(('.png', '.js')):
            continue
        if '/export/' in p or '/template/' in p:   # file downloads, not screens
            continue
        if p.startswith('/admin/') and role != 'superadmin':
            continue
        paths.append(p)
    if role == 'farmer':
        paths = [p for p in paths if p != '/farmer/'] + [f'/farmer/?tab={t}' for t in FARMER_TABS]
    return sorted(set(paths))


def login(page, username):
    page.goto(BASE + '/login/')
    page.fill('#username', username)
    page.fill('#password', QA_PASSWORD)
    page.locator('form button[type=submit], form input[type=submit]').first.click()
    page.wait_for_load_state('networkidle')


def main():
    os.makedirs(os.path.join(OUT, 'shots'), exist_ok=True)
    axe = Axe()
    results, blocked = [], {}
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel=os.environ.get('QA_BROWSER_CHANNEL', 'msedge'))
        for role in ROLES:
            ctx = browser.new_context(**PHONE)

            def route(r):
                host = urlparse(r.request.url).hostname
                if host == LOCAL or (host in ASSET_HOSTS and r.request.method == 'GET'):
                    return r.continue_()
                blocked[host] = blocked.get(host, 0) + 1
                return r.abort()
            ctx.route('**/*', route)
            page = ctx.new_page()
            cur = {'errors': [], 'console': [], 'failed': []}   # reset for every screen
            page.on('pageerror', lambda e: cur['errors'].append(str(e)[:200]))
            page.on('console', lambda m: m.type == 'error' and cur['console'].append(m.text[:200]))
            page.on('requestfailed', lambda q: urlparse(q.url).hostname == LOCAL and cur['failed'].append(
                f'{q.method} {urlparse(q.url).path} {q.failure}'[:160]))
            if role != 'anonymous':
                login(page, USERS[role])
            paths = screens_for(role) if role != 'anonymous' else ['/', '/login/', '/signup/']
            for path in paths:
                cur.update(errors=[], console=[], failed=[])
                errors, console, failed = cur['errors'], cur['console'], cur['failed']
                t0 = time.time()
                try:
                    resp = page.goto(BASE + path, wait_until='load', timeout=45000)
                    page.wait_for_timeout(800)
                    status = resp.status if resp else None
                except Exception as exc:  # noqa: BLE001
                    status = 'timeout'
                    errors.append(str(exc)[:200])
                load_s = round(time.time() - t0, 2)
                overflow = page.evaluate('() => document.documentElement.scrollWidth - window.innerWidth')
                try:
                    if SKIP_AXE:
                        raise LookupError('axe skipped (QA_SKIP_AXE=1)')
                    ax = axe.run(page, options={'runOnly': {'type': 'tag', 'values': [
                        'wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa']}})
                    viol = [{'id': v['id'], 'impact': v['impact'], 'nodes': len(v['nodes'])}
                            for v in ax.response['violations']]
                except LookupError:
                    viol = []
                except Exception as exc:  # noqa: BLE001
                    viol = [{'id': 'axe-error', 'impact': 'n/a', 'nodes': 0, 'detail': str(exc)[:200]}]
                shot = f"{role}{path.replace('/', '_').replace('?', '_').replace('=', '-')}.png"
                page.screenshot(path=os.path.join(OUT, 'shots', shot), full_page=False)
                results.append({'role': role, 'path': path, 'status': status, 'final_url': page.url.replace(BASE, ''),
                                'load_s': load_s, 'js_errors': errors, 'console_errors': console,
                                'failed_local_requests': failed, 'overflow_px': overflow, 'axe': viol})
                print(f'{role:10s} {path:45s} {status} {load_s:5.2f}s overflow={overflow} '
                      f'axe={len(viol)} js={len(errors)}', flush=True)
            ctx.close()
        browser.close()
    json.dump({'base': BASE, 'viewport': PHONE['viewport'], 'screens': results, 'blocked_external': blocked},
              open(os.path.join(OUT, 'screens.json'), 'w', encoding='utf-8'), indent=1)


if __name__ == '__main__':
    main()
