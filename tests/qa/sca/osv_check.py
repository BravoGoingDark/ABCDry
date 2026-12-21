"""Check every dependency against the OSV database (which imports the GitHub
Advisory Database, so each hit carries its GHSA id).

  python osv_check.py <sbom.cdx.json> <mobile/pubspec.lock> <out.json>

Sends only public package names and versions to api.osv.dev (querybatch).
Covers: the Python runtime (CycloneDX SBOM of .venv-render), the Flutter app
(pubspec.lock, ecosystem Pub) and the browser libraries the pages load
(vendored files + jsDelivr URLs, ecosystem npm).
"""
import json
import sys
import urllib.request

import yaml

SBOM, PUBSPEC, OUT = sys.argv[1:4]
OSV = 'https://api.osv.dev/v1'
# Browser libraries: static/dashboard/vendor/* headers and templates' jsDelivr URLs.
NPM = [('leaflet', '1.9.4'), ('leaflet-draw', '1.0.4'), ('chart.js', '4.4.1'), ('chart.js', '4.4.7'),
       ('chartjs-adapter-date-fns', '3.0.0'), ('chartjs-plugin-annotation', '3.0.1')]


def packages():
    out = []
    for c in json.load(open(SBOM, encoding='utf-8')).get('components', []):
        if c.get('purl', '').startswith('pkg:pypi/'):
            out.append(('PyPI', c['name'], c['version']))
    lock = yaml.safe_load(open(PUBSPEC, encoding='utf-8'))
    for name, info in (lock.get('packages') or {}).items():
        if info.get('source') == 'hosted':
            out.append(('Pub', name, str(info['version'])))
    out += [('npm', n, v) for n, v in NPM]
    return out


def post(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 (fixed https URL)
        return json.load(r)


def get(url):
    with urllib.request.urlopen(url, timeout=60) as r:  # noqa: S310
        return json.load(r)


def severity(vuln):
    for key in ('database_specific', ):
        sev = (vuln.get(key) or {}).get('severity')
        if sev:
            return sev.upper()
    for a in vuln.get('affected', []):
        sev = (a.get('ecosystem_specific') or {}).get('severity') or (a.get('database_specific') or {}).get('severity')
        if sev:
            return str(sev).upper()
    return 'UNKNOWN'


def fixed_in(vuln, name):
    fixes = set()
    for a in vuln.get('affected', []):
        if a.get('package', {}).get('name', '').lower() != name.lower():
            continue
        for r in a.get('ranges', []):
            fixes |= {e['fixed'] for e in r.get('events', []) if 'fixed' in e}
    return sorted(fixes)


def main():
    pkgs = packages()
    hits, cache = [], {}
    for i in range(0, len(pkgs), 500):
        chunk = pkgs[i:i + 500]
        res = post(OSV + '/querybatch', {'queries': [
            {'package': {'ecosystem': e, 'name': n}, 'version': v} for e, n, v in chunk]})
        for (eco, name, ver), r in zip(chunk, res['results']):
            for v in r.get('vulns', []):
                vid = v['id']
                if vid not in cache:
                    cache[vid] = get(f'{OSV}/vulns/{vid}')
                full = cache[vid]
                ghsa = [a for a in [vid] + full.get('aliases', []) if a.startswith('GHSA-')]
                cve = [a for a in full.get('aliases', []) if a.startswith('CVE-')]
                hits.append({'ecosystem': eco, 'package': name, 'version': ver, 'id': vid, 'ghsa': ghsa,
                             'cve': cve, 'severity': severity(full), 'summary': (full.get('summary') or '')[:140],
                             'fixed_in': fixed_in(full, name)})
    by_eco = {}
    for e, _, _ in pkgs:
        by_eco[e] = by_eco.get(e, 0) + 1
    json.dump({'packages_checked': by_eco, 'findings': hits}, open(OUT, 'w', encoding='utf-8'), indent=1)
    print('checked', by_eco, 'advisories', len(hits))
    seen = set()
    for h in sorted(hits, key=lambda h: (h['ecosystem'], h['package'], h['id'])):
        key = (h['package'], tuple(h['ghsa']) or h['id'])
        if key in seen:
            continue
        seen.add(key)
        print(f"{h['ecosystem']:5s} {h['package']}=={h['version']:10s} {h['id']:22s} {','.join(h['ghsa'])[:22]:22s} "
              f"{h['severity']:9s} fix={','.join(h['fixed_in'][:3])} {h['summary'][:70]}")


if __name__ == '__main__':
    main()
