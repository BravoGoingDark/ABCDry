# APWRS test report: 12-category quality plan

Run on 2026-12-10, Windows 11, against the working tree of `feat/drought-grid-scenarios` as it stood
(about 170 uncommitted changes, including deleted files), not against `HEAD`. Nothing was committed,
stashed, reset, pushed or deployed.

All network tests (Locust, Wapiti, probes, Playwright, Schemathesis) ran only against servers started for
this run on 127.0.0.1: ports 8765/8766, plus 8771–8775 for the reliability tests. Nothing was sent to the
Render deployment. An offline guard (`tests/qa/offline/sitecustomize.py`) blocked and logged every
non-loopback connection from the app processes, so map, weather and Earth Engine calls failed the way
they would during an outage.

Every number below was observed in this run. Where something could not run, the reason is given.

## 1. Summary

| # | Category | What ran | Final result | Fixed in this run |
|---|---|---|---|---|
| 1 | Unit | Django suite (235 tests), Hypothesis (21 properties), `flutter test` | 235/235, 21/21, 21/21 | 6 property failures, 1 stale test |
| 2 | Integration | Django suite on PostgreSQL 18.3 (psycopg 3.3.10 and psycopg2 2.9.13) and SQLite; migrations on fresh DBs | 235/235 on each | migrations 0010 and 0035 |
| 3 | API contract | Schemathesis 4.35.3 on an OpenAPI spec of the farmer API; role sweep of 235 routes × 6 roles | 961 cases, 5 failures, all business rules or a documented 503; sweep: 0 policy problems | JSON 401/404/500 on API paths, input validation |
| 4 | E2E | Playwright 1.65 (Edge) + axe-core: 146 role-screens (111 paths) at 375×812 | 146/146 load, 0 JS errors; axe: 1 of 67 app screens (was 67) | text contrast |
| 5 | Performance | Locust, 40 users × 3 min, + psutil | p95 2,400 → 150 ms; 22.7 → 37.8 req/s | weather-outage cache, Earth Engine retry cap |
| 6 | Reliability | 4 live fault tests (crash, DB outage, 2 instances, memory) | 4/4 pass | API 500 now JSON |
| 7 | SAST | Semgrep (23 custom rules), Bandit, detect-secrets | Bandit HIGH 5 → 0; see §9 | weak-hash flags, error-detail leaks |
| 8 | SCA | CycloneDX SBOM (91 components), OSV/GHSA (194 packages), pip-audit | 43 advisories (Django 10, DRF 3, filelock 30); none in Pub/npm | none (upgrade needs your decision) |
| 9 | DAST | Wapiti 3.2.3 (19 modules) + 38 targeted probes | probes: 3 findings (was 5); Wapiti's 500s fixed, the rest are header findings or false positives | login throttling, user enumeration, public default admin password, 500 on bad query parameters |
| 10 | Code quality | PMD 7.30 CPD + rules, lizard, coverage.py, ruff | coverage 52.7%; 10 duplicate blocks; mean CCN 4.8 | — |
| 11 | Compatibility | Phone/tablet/desktop crawls; two instances on one DB; Java tools N/A | all screens load at 3 sizes, 0 overflow | — |
| 12 | Portability | Clean pip install, Docker, Render config | resolve OK, install stopped (disk full); Docker daemon off | `.dockerignore` added |

**Not run, no target:** JPype, JUnit 5, PMD Java rules, Flyway, Java 17/21/25. The repository has no Java
code (only the Flutter Android shell `MainActivity.kt`, which PMD's Kotlin rules checked), and Django
migrations manage the schema, not Flyway. PostgreSQL 16 is not installed here, so PostgreSQL 18.3 was used.
SonarQube was out of scope per the plan.

## 2. Fixes made

Each fix comes from a failing test or a confirmed finding, and each has a regression test or a re-run.
Most of these files already had your own uncommitted changes, so `git diff` shows your work and mine
together.

### Correctness

| Where | Problem found | By | Fix |
|---|---|---|---|
| `dashboard/services/farmer_service.py` (`polygon_area_centroid`) | lost precision on small parcels: a 10 m plot's centroid moved by about 2 m | Hypothesis | computes relative to the first corner |
| `dashboard/prediction_engine/physical_helpers.py` (`calculate_wilting_point`) | negative wilting point for some soil inputs | Hypothesis | clamped at 0 |
| `dashboard/views/farmer_views.py` | lists, objects, NUL bytes and lone surrogates in JSON fields gave 500s | Hypothesis, Schemathesis | type checks, `_decimal_or_none`, `_clean_text` |
| `dashboard/data_ingestion_utils.py` (`_calculate_and_save_spi`) | every manual climate entry with rainfall was refused with 400, for every role (import one package too high; date type; Series index) | testing manual data entry | fixed import and types |
| `dashboard/views/ingestion_views.py`, `templates/dashboard/excel_import.html`, `import_logs.html` (new) | import-log page crashed; two templates were missing | role sweep (500s) | aggregate fixed, templates added |
| `dashboard/views/prediction_views.py` (`/analysis/calculations/`) | any text in `snap_date`, or a non-numeric `region_id`, gave 500 | Wapiti | invalid date ignored; bad id → 404 |
| `dashboard/migrations/0010_region_add_missing_fields.py` | raw PostgreSQL-only SQL; the suite could not run on SQLite | baseline run | `RunPython`, works on both |
| `dashboard/migrations/0035_remove_legacy_forecast_models.py` (untracked, yours) | did not apply cleanly on a fresh database | migrate on fresh PG | constraint and index removals put first |
| `dashboard/tests.py:2953` | expected a 302 redirect for a signed-out API call | stale after the JSON-401 fix | expects 401 (the app signs out on 401, `mobile/lib/api.dart:94`) |

### Security

| Where | Problem found | By | Fix |
|---|---|---|---|
| `dashboard/services/login_throttle.py` (new), `auth_views.login_view`, `farmer_views.mobile_login_api` | no brute-force limit: 30 wrong passwords, then the right one worked | DAST probe | 10 failures per username in 15 minutes → 429 (web and app) |
| `dashboard/views/auth_views.py` | web login said "No account found with this username." (user enumeration) | code review after the probes | one message for every failure; inactive-account notice only after a correct password |
| `dashboard/apps.py` | `post_migrate` created superuser `admin` with the password written in the source whenever `DJANGO_SUPERUSER_PASSWORD` was unset (found in the QA database) | DB inspection after Wapiti | the built-in password is used only with DEBUG on; otherwise the account gets an unusable password and a log warning. Render is not affected (`render.yaml` generates the password). |
| `agri_dashboard/middleware.py` | `/api/submit-metrics/` was exempt from login | role sweep | exemption removed; API paths answer JSON 401 when signed out |
| `dashboard/views/sensor_views.py` | viewers could add, move or retire sensors, and subadmins could do so outside their region; bad JSON or coordinates gave 500 | mutation-authorization sweep | permission checks; JSON and coordinate validation |
| `dashboard/views/ingestion_views.py` | exception text returned to the browser (2 places) | Semgrep rule qa-16 | logged with traceback; generic message returned |
| `agri_dashboard/settings.py` | DEBUG off with the built-in `django-insecure-` key started without complaint | review | raises `ImproperlyConfigured` |
| `farmer_views.py`, `retrieval.py`, `assistant_brain.py` | 5 Bandit HIGH (B324): md5/sha1 used for cache keys | Bandit | `usedforsecurity=False` (not security uses) |

### API behaviour and performance

| Where | Problem found | By | Fix |
|---|---|---|---|
| `agri_dashboard/urls.py` | HTML 404 and 500 pages on API paths (the app parses every API answer as JSON) | Schemathesis (ST105), DB-outage test | `handler404` / `handler500` answer JSON under `/api/`, `/farmer/api/`, `/assistant/chat/` |
| `dashboard/services/irrigation_schedule.py` | weather outage: every tasks/irrigation call waited on retries again (2.1 s each) | Locust + profiler | outage remembered for 2 minutes |
| `dashboard/services/sentinel_tiles.py` | Earth Engine start-up retried discovery 5 times (~35 s) while holding a lock; first drought call 26–30 s | Schemathesis timeout + profiler | 1 retry at start-up, 5 for real calls, failure remembered 300 s |
| `templates/`, `static/dashboard/` (22 files) | grey text `#717973`: contrast 4.48 and 4.27 (WCAG AA needs 4.5) on 67 of 67 screens | axe-core | `#646c66`: 5.41 on white, 4.66 on the darkest panel |

### Other

| Where | What |
|---|---|
| `locale/assistant_pairs.py`, `locale/fr|ar/LC_MESSAGES/django.po/.mo` | French and Arabic text for the new "Too many failed sign-ins" message. Rebuilt with the project's own scripts; the `.po` diff contains only that entry. |
| `.dockerignore` (new) | the Dockerfile's `COPY . /app` would have copied `.env`, `.env.production`, `.venv-render`, `.git` and `db.sqlite3` into the image (not verified by a build; the Docker daemon was off) |

## 3. Category details

### 3.1 Unit (pytest, Hypothesis, flutter_test)

**Django suite** (`manage.py test dashboard`, 235 tests):
- Final runs: PostgreSQL + coverage 235/235 OK (155 s); SQLite 235/235 OK (133 s).
- Before the fixes, the SQLite run could not start (migration 0010).

**Hypothesis** (`tests/qa/test_properties.py`):
- The first run failed 6 of 17 properties: polygon area and centroid, wilting point, and farm-edit input handling.
- After the fixes, plus 4 new properties: 21/21.

**Regression tests** (`tests/qa/test_regressions.py`): 20, all pass. They cover every fix above that a test
can reach.

**Final QA pytest run:** 43 passed, 4 skipped. The 4 skipped are the live reliability tests, which ran on
their own (§3.6).

**Flutter:** `flutter test` 21/21. `flutter analyze` gives 3 infos, all the deprecated
`SimpleAttributionWidget`. No Flutter code was changed.

### 3.2 Integration (pytest, PostgreSQL, psycopg)

- Private PostgreSQL 18.3 cluster on 127.0.0.1:55432, holding a live QA database and the test database.
- The Django suite ran with both drivers:
  - psycopg 3.3.10: 235/235.
  - psycopg2 2.9.13, the driver `requirements.txt` installs: 235/235 (104 s).
- `migrate` works on an empty PostgreSQL database and on an empty SQLite database.
- Flyway: N/A (Django migrations).

### 3.3 API contract (Schemathesis, OpenAPI, role sweep)

**OpenAPI spec.** The project has no spec, so I wrote one for the farmer API from the code:
`tests/qa/contract/farmer_api.openapi.yaml`, covering 16 operations and their response schemas.
Schemathesis ran `--checks all` (status codes, content type, response schema, negative data), 40 examples
per operation, plus stateful links.

| Run | Cases | Failures |
|---|---|---|
| First | — | 32 |
| After the first fixes | 950 | 18 |
| Final (`pass1e`) | 961 | 5 |
| DELETE operations | 90 | 0 (2 HTML 404s in the first run) |

The 5 final failures are all expected:
- **4 × ST202** ("schema-valid request rejected") are business rules JSON Schema cannot express: a polygon
  with zero area, and an activity date more than a year ago (2 operations each).
- **1 × ST101** is `/farmer/api/drought-now/` answering its documented 503, because Earth Engine is
  unreachable offline.

In one interim run, `task_key` over 80 characters was accepted. The app cuts it to 80 characters on
purpose (`farmer_views.py:494`), so the spec was wrong and has been corrected.

**Role sweep** (`tests/qa/test_role_sweep.py`): every route in the URL conf × anonymous, viewer, subadmin,
superadmin, farmer and farmer2.
- 235 routes, 1,410 requests.
- Final: 0 policy problems, 0 GET side effects.
- Mutation-authorization probes: 0 problems. The superadmin positive control succeeded on all 9 admin
  actions.
- Cross-farmer (IDOR) farm access was refused for everyone.
- Three routes answer 502/503 because their upstreams are offline (`/api/live-metrics/`,
  `/api/weather-forecast/`, `/farmer/api/drought-now/`). These are reported as "upstream unavailable",
  not as errors.

The plan's figure of "155 endpoints" did not match this tree: the URL conf has 235 routes, and all of them
were swept.

### 3.4 E2E (Playwright + axe-core)

**Setup:**
- Microsoft Edge 158 through Playwright 1.65; the Chromium build Playwright wanted is not installed.
- Phone context: 375×812, DPR 2, touch, Android user agent.
- Each role signs in through the login form, then visits every HTML route it may open. The farmer visits
  the 5 tabs of the farmer app.
- 146 role-screens (anonymous 3, viewer 14, subadmin 21, superadmin 103, farmer 5) over 111 distinct paths.
  The plan said 88 screens; this tree has 111.

**Final run:**
- 146/146 answered 200.
- 0 page JS errors, 0 console errors, 0 failed local requests, 0 horizontal overflow.
- No request to a non-allowed host.
- Load time: p50 0.97 s, p95 3.02 s, max 4.79 s.

**axe (WCAG 2.0/2.1 A and AA):**

| Screens | Before | After |
|---|---|---|
| App screens (67) | 67 with serious `color-contrast` (146 nodes) + 1 `nested-interactive` | 1: `nested-interactive` on the landing map (`#landing-map`) |
| Django admin screens (79) | 79 with `color-contrast` (Django's `#79aec8` button) + `meta-viewport` (`user-scalable=no` in Django 4.2's admin template) | unchanged: third-party templates, not edited |

The Flutter screens are covered by `flutter test`. They were not run on the emulator in this session.

### 3.5 Performance (Locust + psutil)

**Setup:**
- `tests/qa/perf/locustfile.py`: 4 farmer-app users per staff user, mixed reads plus activity posts.
- 40 users, spawn rate 4/s, 3 minutes.
- Waitress with 8 threads (gunicorn does not run on Windows); all upstreams offline.

| | Before fixes | After fixes |
|---|---|---|
| Requests | 4,076 | 6,777 |
| Throughput | 22.71 req/s | 37.78 req/s |
| p50 / p90 / p95 / p99 | 360 / 2,100 / 2,400 / 3,100 ms | 35 / 110 / 150 / 380 ms |
| Max / mean | 33,141 / 704 ms | 3,463 / 57 ms |
| Server CPU mean / max (psutil) | 42% / 123% | 55% / 120% |
| Server RSS start → end | 200 → 254 MB | 203 → 244 MB |

**Per endpoint:**
- Tasks: p50 2,300 → 43 ms.
- Irrigation: p50 1,400 → 58 ms.
- Drought prediction: p95 25,000 → 3,000 ms.

**Root causes (cProfile):**
- During a weather outage, `open_meteo_get` waits 1 s between retries, and every tasks request asked twice
  with nothing remembered.
- Earth Engine start-up retried discovery for about 35 s while holding a lock.

**The only Locust failures** (491 in the final run) are `/farmer/api/farms/[id]/advice/` 404s. This is the
designed "No region with climate data is available near this farm." answer for the QA seed farm. Because
of them Locust exits with code 1.

### 3.6 Reliability (pytest with process and DB control, psutil)

`tests/qa/reliability/test_reliability.py`, 4/4 pass:

1. **Crash and restart.** The real server process was killed mid-traffic, with 4 clients running.
   - 1,361 requests in total.
   - 8 connection errors, all during the 8.7 s restart.
   - 0 wrong statuses; 588/588 OK after the restart.
2. **Database outage.** `pg_ctl stop` with the server running.
   - All 5 requests answered 500 after about 12.4 s each. A refused connection to a local port takes about
     2 s per attempt on Windows; this was not measured on Linux.
   - The server recovered 0.08 s after PostgreSQL was back, in the same process, with no restart.
   - These 500s were HTML pages. API paths now answer JSON (§2; checked by a unit test, but the live outage
     test was not repeated).
3. **Two instances, one database.** A write on instance A was visible on instance B. After A died, B
   answered 20/20 requests, and a delete on B returned 200.
4. **Memory.** 1,500 requests after warm-up: RSS 203.2 → 204.0 MB (+0.8 MB).

Two harness bugs were found and fixed while running these tests:
- A venv `python.exe` on Windows is a launcher with the server as a child process. The first memory run
  therefore measured the 5 MB launcher. Its result was discarded; the numbers above are from the server
  process.
- `pg_ctl` with captured output pipes hung forever.

### 3.7 SAST (Semgrep, Bandit, detect-secrets)

Three scans: before the fixes (baseline), after the main fixes, and on the final code.

| Tool | Baseline | Final | Notes |
|---|---|---|---|
| Semgrep, 23 custom rules (`tests/qa/semgrep-rules.yml`), 156 files | 45 findings + 1 rule error | 49 findings, 0 errors (ERROR 4, WARNING 9, INFO 36) | see below |
| Bandit, app code | 70: HIGH 5, MEDIUM 13, LOW 52 | 66: HIGH 0, MEDIUM 13, LOW 53 | see below |
| detect-secrets, git-tracked files | 19 files, 570 hits | 20 files, 613 hits | see below |

**Semgrep.** The total went up because the baseline's broken rule (qa-16, exception detail sent to the
client) now runs.
- qa-16: 4 hits found, 2 fixed. The 2 left send deliberate user-facing messages
  (`DataIngestionError`, `SentinelUnavailable`).
- qa-02 (SQL built with an f-string), 4 hits: 2 are in my rewritten migration 0010. It formats a constant
  list of column names, so these are false positives.
- The rest is unchanged: 22 `|safe` filters, 8 bare `except: pass`, 3 `innerHTML` templates,
  2 `csrf_exempt` (the token-authenticated farmer API), and the insecure-key / DEBUG-default checks.

**Bandit.** All 5 HIGH were B324 (md5/sha1 used for cache keys) and are fixed.
- The +1 LOW is `apps.py`: the development-only fallback password is now a plain assignment.
- The 13 MEDIUM left:
  - B314 XML parsing in `scripts/convert_*.py` (6): offline converters.
  - B113 `requests` without a timeout (4): false positives; the timeout is passed through a variable.
  - B608 in `load_render_fixture` (2).
  - B310 in `analytics_views.py:82`: a fixed https URL.
- 91 more results come from `tests/` and are not counted.

**detect-secrets.**
- 569 of the 613 hits are content hashes in `graphify-out/`.
- The `apps.py` hit is the same development-only password, now flagged in its new form.
- Worth a human look: `.env.production` (5), `config/pgbouncer_userlist.txt` (3), `config/pgbouncer.ini`
  (2), `database/database_schema_timescaledb.sql` (2).

### 3.8 SCA (CycloneDX SBOM, GitHub Advisory Database)

**Inputs:**
- `cyclonedx-py` SBOM of `requirements.txt` resolved in `.venv-render`: 91 components.
- `mobile/pubspec.lock`: 97 hosted Pub packages.
- The 6 npm libraries loaded from CDNs (leaflet 1.9.4, leaflet-draw 1.0.4, chart.js 4.4.1 and 4.4.7,
  chartjs-adapter-date-fns 3.0.0, chartjs-plugin-annotation 3.0.1).

All 194 were checked through the OSV batch API, which includes GHSA (`tests/qa/sca/osv_check.py`).
pip-audit served as a cross-check.

**Results: 43 advisories, all in PyPI packages. None for Pub or npm.**

- **Django 4.2.30: 10.**
  - 1 HIGH (GHSA-wvqv-fj8w-qmhm): GeoDjango. Not reachable here; `django.contrib.gis` is only in the
    unused `settings_production.py`.
  - 3 MODERATE: two GeoDjango/GDAL, one `DomainNameValidator`.
  - 4 LOW: the cache middleware, which is not used, and the signed-cookie salt.
  - 2 with no severity given.
  - Django 4.2 is end of life; the fixes are in 5.2.x and 6.x only.
- **djangorestframework 3.17.2: 3 HIGH** (Accept-header DoS, JSONParser codec, `TokenProxy.delete`).
  - The project uses DRF only for its token model. Only `TokenProxy` is reachable, through the admin.
  - Fixed in 3.18.2, but the current pins still resolve to 3.17.2.
- **filelock 4.2.12 (installed): 30** (5 MODERATE, 25 LOW). A fresh install resolves 4.4.2, which is
  fixed.

None of the 6 CDN `<script>`/`<link>` tags uses Subresource Integrity (0 `integrity` attributes).

### 3.9 DAST (Wapiti 3 + targeted probes)

**Wapiti 3.2.3** ran against `http://127.0.0.1:8766/`, signed in as the viewer, with scope "folder".
`/logout/` and `/i18n/setlang/` were excluded, and bug reports to the Wapiti developers were off
(`--no-bugreport`).

The 19 modules used: backup, brute_login_form, cookieflags, crlf, csp, csrf, exec, file, htaccess,
http_headers, ldap, methods, permanentxss, redirect, sql, timesql, xss, shellshock, upload.

Left out:
- Modules that need an outside callback host or online data: ssrf, xxe, log4shell, spring4shell,
  takeover, wapp, nikto, htp.
- Modules that don't apply to a plain-HTTP local app: ssl, https_redirect, cms, wp_enum, network_device,
  buster.

The offline guard logged no outgoing connection. The scan took 488 s and crawled 154 pages.

| Wapiti result | Count | Verdict |
|---|---|---|
| CSP not set | 1 | real, open (see §5) |
| CSRF "token not properly checked" on `/metrics/.../delete/` | 27 | **false positive**: re-sent without a token and with a forged token as viewer and as superadmin → 403 CSRF every time; no rows were deleted. The viewer may not delete anyway, so Wapiti's baseline answer was already an error. |
| `csrftoken` without HttpOnly | 1 | Django default (page JavaScript reads it); accepted |
| `csrftoken` / `messages` without Secure | 2 | the scanned instance uses plain-HTTP cookies on purpose; the production-like instance sets Secure (probe-verified for `csrftoken`; `messages` follows `SESSION_COOKIE_SECURE`) |
| HTTP 500 on `/analysis/calculations/` (`snap_date`, `region_id`) | 6 anomalies | **fixed**; Wapiti's payloads re-sent: 200 / 404 |
| "Interesting HTTP methods" | 86 | informational |

No SQL injection, XSS, command execution, file disclosure, CRLF, LDAP, open redirect, shellshock or
upload finding. Wapiti was not re-run in full after the fixes; its failing payloads were re-sent by hand.

**Targeted probes** (`tests/qa/dast/probes.py`, 38 probes). The final run found 3; the first found 5.

| Probe | First run | Final run |
|---|---|---|
| Brute force `/login/` (30 attempts) | no limit; the right password then worked | **429 from attempt 11**, including the right password |
| Brute force `/farmer/api/auth/login/` | no limit | **429** |
| App-login user enumeration | same answer for both | same answer; the lockout also applies to unknown usernames (10 × 401, then 429) |
| Web-login user enumeration | — (found by code review) | fixed: one message for every failure |
| HSTS / CSP headers on both logins | missing | **still missing** (recommendation) |
| TRACE | 200 (returns the login page, no request echo) | same, low |

**Passed in both runs:**
- Cookie flags: Secure, HttpOnly on `sessionid`, SameSite=Lax.
- The session id rotates at login.
- CSRF is enforced (403) on submit-metrics, delete-all and login.
- 5 open-redirect payloads were all refused.
- No SQL error or reflected XSS on 7 parameters.
- A foreign `Host` header gets 400.
- Sensitive files (`.env`, `.git/`, …) get 302/404.
- No debug page.
- A token in the query string is refused; a forged token gets 401.
- No CORS grant for a foreign origin.

`manage.py check --deploy`: 2 warnings, W004 (no `SECURE_HSTS_SECONDS`) and W008 (no
`SECURE_SSL_REDIRECT`; Render redirects to HTTPS itself).

### 3.10 Code quality (PMD 7 + CPD, lizard, coverage, ruff)

- **Coverage** (Django suite, PostgreSQL, branch coverage, migrations and tests excluded):
  - Final: 52.7%, 6,131 of 10,952 statements; 3,710 branches, 487 partial.
  - The run earlier in the session measured 50.1%.
  - Weakest files with more than 50 statements:

    | File | Coverage |
    |---|---|
    | `data_ingestion_utils.py` | 6.5% |
    | `ingestion_views.py` | 9.5% |
    | `backfill_climate_monthly.py` | 12.0% |
    | `basin_climate.py` | 22.5% |
    | `admin_views.py` | 27.4% |
    | `pull_satellite`, `repair_satellite`, `benchmark_drought_grid`, `backfill_rs_monthly`, `export_render_fixture`, `load_render_fixture` (commands) | 0% |
    | `settings_production.py` | 0% |

- **PMD 7.30.0** (downloaded from GitHub, SHA-256 checked, run on Java 17.0.8):
  - CPD on Python: 10 duplicate blocks, 236 duplicated lines. The biggest pair is
    `backfill_climate_monthly` vs `backfill_rs_monthly`; others are in `analytics_views`,
    `data_ingestion_utils` and `models`.
  - CPD on JavaScript and Dart: 0 duplicates. One file each was skipped by the lexer: `drought_grid_map.js`
    (character U+00B7) and `mobile/lib/widgets.dart`.
  - PMD JavaScript rules: 109 violations: GlobalVariable 46, IfStmtsMustUseBraces 44, AvoidTrailingComma
    17, IfElseStmtsMustUseBraces 2.
  - PMD Kotlin (`MainActivity.kt`): 0.
  - PMD Java: N/A (no Java code).
- **lizard** (Python, JS, Dart), final code: 30,364 NLOC, 1,552 functions, mean cyclomatic complexity 4.8,
  84 functions over CCN 15 or 100 lines.
- **ruff**, final code:
  - Default rules: 459 (463 at baseline).
  - Extended set (E, F, W, B, S, UP, SIM, DJ, PL): 4,255 (4,243 at baseline).
    - The +12 is in files edited in this run, mostly `sentinel_tiles.py` (+6) and `apps.py` (+4).
    - Migration 0010 went down by 6.
    - The new `login_throttle.py` has 0.

### 3.11 Compatibility

**Java 17/21/25, JUnit 5, JPype:** N/A. There is no Java code. JDK 17.0.8 is present and was used only to run
PMD.

**Device profiles** (same 146 role-screens; axe skipped for the extra sizes):

| Profile | Loaded | JS errors | Overflow | Load p50 / p95 |
|---|---|---|---|---|
| Phone 375×812, touch, DPR 2 | 146/146 | 0 | 0 | 0.97 / 3.02 s |
| Tablet 768×1024 | 146/146 | 0 | 0 | 0.96 / 1.73 s |
| Desktop 1366×768 | 146/146 | 0 | 0 | 0.97 / 1.71 s |

At desktop width, 57 screens logged map-tile requests as `ERR_ABORTED`. The crawler leaves each page
after 0.8 s, and the browser cancels the tile loads still in flight. Requested directly, each of those
tiles answers 200 in under 15 ms. This is the harness, not an app failure.

Only Chromium-based Edge was available. Firefox and WebKit were not installed, so they were not tested.

**Two instances on one database:**
- The reliability test passed (§3.6).
- Ports 8765 (Secure cookies) and 8766 (plain-HTTP cookies) also ran side by side on one database for
  the whole session.

**Runtimes:**
- Python 3.11.5 was tested; `runtime.txt` asks for 3.11.9 and the Dockerfile uses `python:3.11-slim`.
- PostgreSQL 18.3 and SQLite.
- Both psycopg drivers.

### 3.12 Portability

**Clean install** of `requirements.txt` into a new Python 3.11 venv:
- Dependency resolution and download succeeded: 84 packages, including a 127 MB torch wheel and a 102 MB
  xgboost wheel.
- The install then failed because drive C: ran out of space. It was not retried (see §6).
- `pip check` on the existing `.venv-render`: no broken requirements.

**Docker:**
- The CLI (29.10.1) is installed, but the daemon was not running. I did not start it: an image with torch
  needs several GB and about 1 GB was free. No image was built.
- Review of the Dockerfile:
  - There was no `.dockerignore`, so `COPY . /app` would bake secrets and local environments into the
    image; one is added now.
  - The image does not set `DEBUG`, and `settings.py` defaults `DEBUG` to True when it is unset.

**Render** (`render.yaml`):
- Build: `build.sh` (pip install + `collectstatic --clear`).
- Start: `migrate`, `verify_data`, gunicorn with 1 worker.
- Environment: `DEBUG=False`, generated `DJANGO_SUPERUSER_PASSWORD`, Python 3.11.9.
- `collectstatic` and `migrate` on an empty database both work locally.
- Note: torch and xgboost are imported only by the `benchmark_drought_grid` command and
  `scripts/train_xgboost_quick.py`, yet they are runtime requirements.

## 4. What could not run, and why

| Item | Reason |
|---|---|
| JPype, JUnit 5, PMD Java, Flyway, Java 17/21/25 | no Java code; schema managed by Django migrations |
| PostgreSQL 16 | not installed; 18.3 used |
| Docker build/run | daemon not running; not enough disk for an image with torch |
| Finishing the clean `pip install` | disk full |
| gunicorn | does not run on Windows; waitress used for every server test |
| Full Wapiti re-run after fixes | its 6 failing payloads re-sent by hand instead |
| Live DB-outage test after the JSON-500 fix | covered by a unit test only |
| Flutter app on the emulator; Firefox/WebKit | not run (Flutter covered by `flutter test`; only Edge installed) |
| SonarQube | excluded by the plan |

## 5. Open findings and recommendations (not changed)

1. **`.env.production` is tracked by git** (`git ls-files` lists it although `.gitignore` excludes it), and
   detect-secrets flags secret-like values in tracked files. I did not open it. Rotate whatever it holds,
   then `git rm --cached .env.production`.
2. **HSTS and CSP headers are missing.**
   - Set `SECURE_HSTS_SECONDS` from the environment on Render.
   - A CSP needs the CDN hosts allowed. Tailwind's CDN build would need `'unsafe-inline'` styles; serving
     compiled CSS would avoid that.
   - Add SRI hashes to the CDN tags.
3. **Upgrade Django 4.2 (end of life, 10 advisories) to 5.2 LTS.**
   - The `STORAGES` setting replaces `STATICFILES_STORAGE`.
   - Upgrade DRF to 3.18.2 (3 HIGH advisories).
4. **Docker:** add `ENV DEBUG=False` with a build-time-only `SECRET_KEY` for `collectstatic`. Consider
   making `DEBUG` default to False in `settings.py`.
5. **Move torch and xgboost to a separate requirements file** for the benchmark command. This makes builds
   smaller and faster.
6. **The login throttle counts in each process's memory.**
   - It is exact with Render's single worker. With more workers or instances, each keeps its own count;
     `django-redis` is already a dependency.
   - Counting per username means anyone can lock an account for 15 minutes with 10 bad passwords. This
     trade-off was chosen because every client reaches Render through the same proxy, so per-IP counting
     would lock everyone out together.
7. **Coverage gaps:** Excel/CSV ingestion (`ingestion_views`, `data_ingestion_utils`) and the satellite
   commands have almost no tests.
8. **Smaller items:**
   - `nested-interactive` on the landing map.
   - TRACE should answer 405.
   - Flutter `SimpleAttributionWidget` deprecation (3 infos).
   - PMD JS: 46 global variables, 46 `if`s without braces.
   - CPD duplicate: `backfill_climate_monthly` / `backfill_rs_monthly`.
   - Django-admin contrast and viewport issues are third-party.

## 6. Incident during the run

Drive C: (476 GB) was nearly full when the run started.

**What happened:**
- The clean `pip install` filled the disk to 11 MB free.
- That made one write fail: the contrast replacement truncated `templates/dashboard/admin_edit_user.html`
  to 0 bytes.

**Recovery:**
- I stopped the install and deleted only files this run had created: the clean venv (399 MB), the PMD zip
  (130 MB) and 198 pip temp folders from this run.
- The truncated file had not been modified before this run: git status at the start did not list it. It
  was restored from `HEAD` and the colour change re-applied (a 1-line diff).
- Every other file written in that window was checked: it parses, or diffs cleanly. PostgreSQL logged no
  PANIC.
- After that, files were written atomically (temp file + rename).

About 1 GB was free at the end.

## 7. Harness (all under `tests/qa/`)

| File | Purpose |
|---|---|
| `settings_qa.py`, `pytest.ini`, `conftest.py`, `qa_seed.py` | settings for the private PostgreSQL cluster; seed of users, farms, tokens, sensors and climate history (test-only password in `qa_seed.py`) |
| `offline/sitecustomize.py` | blocks and logs every non-loopback connection |
| `test_properties.py`, `test_regressions.py`, `test_role_sweep.py` | Hypothesis, regression tests, route × role sweep |
| `contract/farmer_api.openapi.yaml` | farmer API contract for Schemathesis |
| `perf/locustfile.py`, `perf/sample_process.py` | load test (aborts on any non-local host), psutil sampler |
| `reliability/test_reliability.py` | live fault tests (`-m live`; need `QA_IDS` and `QA_PG_DATA`) |
| `e2e/run_screens.py` | Playwright + axe crawl (`QA_VIEWPORT`, `QA_ROLES`, `QA_SKIP_AXE`) |
| `dast/probes.py` | 38 targeted probes, local hosts only |
| `sca/osv_check.py` | OSV/GHSA batch check of the SBOM, `pubspec.lock` and CDN libraries |
| `semgrep-rules.yml` | the 23 custom Semgrep rules |

Raw outputs (logs, JSON, screenshots, Locust CSVs) are in this run's scratch folder and are not part of the
repository.
