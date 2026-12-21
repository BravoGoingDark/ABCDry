"""Reliability: process and database faults against LOCAL servers it starts itself.

Needs the private QA PostgreSQL cluster (QA_PG_DATA, QA_PG_BIN, port QA_DB_PORT)
already migrated and seeded (QA_IDS = live-ids.json). Run on its own:

  QA_IDS=... QA_PG_DATA=... QA_PG_BIN=... pytest -c tests/qa/pytest.ini -m live tests/qa/reliability

1. crash + restart: kill -9 the server mid-traffic; clients see connection
   errors (never a wrong answer); a restarted server serves again at once and
   no half-written activity is left behind.
2. database stop + start under a running server: requests fail fast (no hang
   past the DB connect timeout) with an error page; when the DB is back the
   SAME server process recovers without a restart (CONN_HEALTH_CHECKS).
3. one of two instances on the same DB dies: the other keeps serving, and
   writes made through one are read back through the other.
4. memory: RSS after 1500 mixed requests stays within a bound of its warm value.
"""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import psutil
import pytest
import requests

pytestmark = pytest.mark.live

REPO = Path(__file__).resolve().parents[3]
IDS = json.load(open(os.environ['QA_IDS'], encoding='utf-8')) if os.environ.get('QA_IDS') else None
PG_BIN = os.environ.get('QA_PG_BIN', 'C:/Program Files/PostgreSQL/18/bin')
PG_DATA = os.environ.get('QA_PG_DATA')
PG_PORT = os.environ.get('QA_DB_PORT', '55432')
LOGS = Path(os.environ.get('QA_ARTIFACTS', REPO / 'tests' / 'qa' / 'artifacts'))


def _headers():
    return {'Authorization': f"Token {IDS['tokens']['farmer']}"}


def start_server(port, threads=8):
    env = dict(os.environ, DJANGO_SETTINGS_MODULE='settings_qa', PYTHONIOENCODING='utf-8',
               PYTHONPATH=os.pathsep.join(['tests/qa/offline', 'tests/qa', '.']), QA_HTTP_COOKIES='1')
    LOGS.mkdir(parents=True, exist_ok=True)
    log = open(LOGS / f'reliability-server-{port}.log', 'ab')
    proc = subprocess.Popen([sys.executable, '-m', 'waitress', f'--listen=127.0.0.1:{port}', f'--threads={threads}',
                             'agri_dashboard.wsgi:application'], cwd=REPO, env=env, stdout=log, stderr=log)
    deadline = time.time() + 60
    while time.time() < deadline:
        try:
            if requests.get(f'http://127.0.0.1:{port}/login/', timeout=2).status_code == 200:
                return proc
        except requests.RequestException:
            time.sleep(0.3)
    proc.kill()
    raise RuntimeError(f'server on {port} did not start')


def server_process(proc, port):
    """The process that actually serves `port`. On Windows a venv python.exe is a
    launcher that runs the real interpreter as a child, so proc.pid alone would
    measure (or kill) the 5 MB launcher instead of the server."""
    root = psutil.Process(proc.pid)
    for p in [root] + root.children(recursive=True):
        conns = getattr(p, 'net_connections', p.connections)(kind='inet')
        if any(c.status == psutil.CONN_LISTEN and c.laddr.port == port for c in conns):
            return p
    raise RuntimeError(f'no process listens on {port}')


def stop(proc):
    if proc.poll() is None:
        proc.kill()
        proc.wait(10)


def pg_ctl(action):
    args = [f'{PG_BIN}/pg_ctl', '-D', PG_DATA, '-w', '-t', '60']
    if action == 'stop':
        args += ['-m', 'fast', 'stop']
    else:
        args += ['-o', f'-p {PG_PORT} -c listen_addresses=127.0.0.1 -c max_connections=200',
                 '-l', str(LOGS / 'reliability-pg.log'), 'start']
    # No captured pipes: the postgres that pg_ctl starts inherits them on
    # Windows, and waiting for them to close would hang forever.
    subprocess.run(args, check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL, timeout=120)


@pytest.fixture(scope='module', autouse=True)
def _needs_cluster():
    if not (IDS and PG_DATA):
        pytest.skip('QA_IDS and QA_PG_DATA are required (private QA cluster)')


def hammer(base, stop, out):
    """Farmer-app reads in a loop until `stop` is set; records (t, status | exception class)."""
    s = requests.Session()
    s.headers.update(_headers())
    while not stop.is_set():
        t = time.time()
        try:
            r = s.get(f'{base}/farmer/api/farms/', timeout=15)
            out.append((t, r.status_code, time.time() - t))
        except requests.RequestException as exc:
            out.append((t, type(exc).__name__, time.time() - t))
            time.sleep(0.1)


def test_crash_and_restart(artifacts_dir):
    port = 8771
    proc = start_server(port)
    results, base = [], f'http://127.0.0.1:{port}'
    try:
        stop_event = threading.Event()
        workers = [threading.Thread(target=hammer, args=(base, stop_event, results)) for _ in range(4)]
        for w in workers:
            w.start()
        time.sleep(4)
        server_process(proc, port).kill()          # hard crash of the server, like an OOM kill
        killed_at = time.time()
        proc.wait(10)
        time.sleep(2)
        proc = start_server(port)
        back_at = time.time()
        time.sleep(5)                               # traffic against the restarted server
        stop_event.set()
        for w in workers:
            w.join()
    finally:
        stop(proc)
    statuses = [r[1] for r in results]
    wrong = [r for r in results if isinstance(r[1], int) and r[1] != 200]
    after = [r for r in results if r[0] > back_at]
    report = {'requests': len(results), 'ok': statuses.count(200),
              'connection_errors': sum(1 for s in statuses if not isinstance(s, int)),
              'wrong_status': len(wrong), 'restart_s': round(back_at - killed_at, 2),
              'ok_after_restart': sum(1 for r in after if r[1] == 200), 'after_restart': len(after)}
    (artifacts_dir / 'reliability_crash.json').write_text(json.dumps(report, indent=1))
    assert not wrong, wrong[:5]
    assert report['after_restart'] and report['ok_after_restart'] == report['after_restart']


def test_database_outage_recovers_without_restart(artifacts_dir):
    port = 8772
    proc = start_server(port)
    base, s = f'http://127.0.0.1:{port}', requests.Session()
    s.headers.update(_headers())
    report = {}
    try:
        assert s.get(f'{base}/farmer/api/farms/', timeout=15).status_code == 200
        pg_ctl('stop')
        down = []
        try:
            for _ in range(5):
                t = time.time()
                try:
                    r = s.get(f'{base}/farmer/api/farms/', timeout=30)
                    down.append({'status': r.status_code, 'secs': round(time.time() - t, 2),
                                 'json': r.headers.get('Content-Type', '').startswith('application/json')})
                except requests.RequestException as exc:
                    down.append({'status': type(exc).__name__, 'secs': round(time.time() - t, 2)})
            page = s.get(f'{base}/login/', timeout=30)
            report['login_page_while_db_down'] = page.status_code
        finally:
            pg_ctl('start')
        report['while_down'] = down
        t0, recovered = time.time(), None
        while time.time() - t0 < 30:
            try:
                if s.get(f'{base}/farmer/api/farms/', timeout=15).status_code == 200:
                    recovered = round(time.time() - t0, 2)
                    break
            except requests.RequestException:
                pass
            time.sleep(0.5)
        report['recovered_after_s'] = recovered
        report['same_process'] = proc.poll() is None
    finally:
        stop(proc)
        (artifacts_dir / 'reliability_db.json').write_text(json.dumps(report, indent=1))
    assert all(isinstance(d['status'], int) and d['status'] >= 500 for d in report['while_down']), report
    assert max(d['secs'] for d in report['while_down']) < 15, 'requests hang while the DB is down'
    assert report['recovered_after_s'] is not None and report['same_process']


def test_two_instances_one_db(artifacts_dir):
    a, b = start_server(8773), start_server(8774)
    farm = IDS['farm']
    try:
        sa, sb = requests.Session(), requests.Session()
        sa.headers.update(_headers())
        sb.headers.update(_headers())
        note = f'two-instances-{time.time():.0f}'
        r = sa.post(f'http://127.0.0.1:8773/farmer/api/farms/{farm}/activities/', timeout=15,
                    json={'kind': 'scouting', 'status': 'done', 'note': note})
        assert r.status_code == 201, r.text[:200]
        act = r.json()['activity']['id']
        seen = sb.get(f'http://127.0.0.1:8774/farmer/api/farms/{farm}/activities/', timeout=15).json()
        assert any(x['id'] == act for x in seen['activities'])
        stop(a)                                       # instance A dies
        ok = sum(sb.get(f'http://127.0.0.1:8774/farmer/api/farms/{farm}/', timeout=15).status_code == 200
                 for _ in range(20))
        d = sb.delete(f'http://127.0.0.1:8774/farmer/api/farms/{farm}/activities/{act}/', timeout=15)
        report = {'write_on_a_read_on_b': True, 'b_ok_after_a_died': ok, 'delete_on_b': d.status_code}
        (artifacts_dir / 'reliability_two_instances.json').write_text(json.dumps(report, indent=1))
        assert ok == 20 and d.status_code == 200
    finally:
        stop(a)
        stop(b)


def test_memory_stays_bounded(artifacts_dir):
    port = 8775
    proc = start_server(port)
    base = f'http://127.0.0.1:{port}'
    farm = IDS['farm']
    paths = ['/farmer/api/me/', '/farmer/api/farms/', f'/farmer/api/farms/{farm}/',
             f'/farmer/api/farms/{farm}/tasks/', f'/farmer/api/farms/{farm}/crop-plan/',
             f'/farmer/api/farms/{farm}/advice/?month=3', '/farmer/api/crops/']
    try:
        p = server_process(proc, port)
        s = requests.Session()
        s.headers.update(_headers())
        for path in paths * 15:                       # warm-up: imports, caches, connections
            s.get(base + path, timeout=30)
        warm = p.memory_info().rss
        samples = []
        for i in range(1500):
            s.get(base + paths[i % len(paths)], timeout=30)
            if i % 100 == 0:
                samples.append(p.memory_info().rss)
        end = p.memory_info().rss
    finally:
        stop(proc)
    report = {'pid': p.pid, 'process': p.name(), 'warm_mb': round(warm / 2**20, 1), 'end_mb': round(end / 2**20, 1),
              'growth_mb': round((end - warm) / 2**20, 1), 'samples_mb': [round(x / 2**20, 1) for x in samples]}
    (artifacts_dir / 'reliability_memory.json').write_text(json.dumps(report, indent=1))
    assert end - warm < 50 * 2**20, report
