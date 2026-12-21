"""Load profile for a LOCAL server only (never Render or any external host).

Two kinds of users, in the proportion the product expects (many farmers on
the mobile app, a few staff on the dashboard):

* FarmerApp (weight 4): the Flutter app's calls with a token -- opening the
  app, the farm screen, the water / crop plan, logging an activity.
* Staff (weight 1): a viewer browsing the dashboard pages and their JSON feeds.

Run (from the repo root):
  QA_IDS=<live-ids.json> locust -f tests/qa/perf/locustfile.py --host http://127.0.0.1:8766 \
      --headless -u 40 -r 4 -t 3m --csv <out>/locust
"""
import json
import os
import random
import re
import sys
from datetime import date
from urllib.parse import urlparse

from locust import HttpUser, between, events, task

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from qa_seed import QA_PASSWORD  # noqa: E402  (test password of the private QA cluster)

IDS = json.load(open(os.environ['QA_IDS'], encoding='utf-8'))


@events.test_start.add_listener
def _local_only(environment, **_):
    host = urlparse(environment.host or '').hostname
    if host not in ('127.0.0.1', 'localhost', '::1'):
        raise SystemExit(f'refusing to load-test a non-local host: {host!r}')


class FarmerApp(HttpUser):
    weight = 4
    wait_time = between(1, 3)

    def on_start(self):
        self.client.headers['Authorization'] = f"Token {IDS['tokens']['farmer']}"
        self.farm = IDS['farm']

    @task(4)
    def open_app(self):
        self.client.get('/farmer/api/me/')
        self.client.get('/farmer/api/farms/')

    @task(3)
    def farm_screen(self):
        f = self.farm
        self.client.get(f'/farmer/api/farms/{f}/', name='/farmer/api/farms/[id]/')
        self.client.get(f'/farmer/api/farms/{f}/tasks/', name='/farmer/api/farms/[id]/tasks/')
        self.client.get(f'/farmer/api/farms/{f}/activities/', name='/farmer/api/farms/[id]/activities/')

    @task(2)
    def plans(self):
        f = self.farm
        self.client.get(f'/farmer/api/farms/{f}/irrigation/', name='/farmer/api/farms/[id]/irrigation/')
        self.client.get(f'/farmer/api/farms/{f}/crop-plan/', name='/farmer/api/farms/[id]/crop-plan/')
        self.client.get(f'/farmer/api/farms/{f}/advice/?month={random.randint(1, 12)}',
                        name='/farmer/api/farms/[id]/advice/')

    @task(1)
    def crops(self):
        self.client.get('/farmer/api/crops/')

    @task(1)
    def log_activity(self):
        f = self.farm
        with self.client.post(f'/farmer/api/farms/{f}/activities/', name='/farmer/api/farms/[id]/activities/ POST',
                              json={'kind': 'scouting', 'status': 'done', 'date': date.today().isoformat(),
                                    'note': 'locust'}, catch_response=True) as r:
            if r.status_code == 400 and 'full' in r.text:
                r.success()      # the per-farm log cap was reached: an expected answer
            elif r.status_code != 201:
                r.failure(f'HTTP {r.status_code}')


class Staff(HttpUser):
    weight = 1
    wait_time = between(2, 5)

    def on_start(self):
        page = self.client.get('/login/', name='/login/ GET')
        token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', page.text)
        self.client.post('/login/', name='/login/ POST', data={
            'username': 'qa_viewer', 'password': QA_PASSWORD,
            'csrfmiddlewaretoken': token.group(1) if token else ''}, headers={'Referer': self.host + '/login/'})

    @task(3)
    def dashboard(self):
        self.client.get('/dashboard/')
        self.client.get('/api/sensors/')

    @task(2)
    def analysis(self):
        self.client.get('/analysis/')
        self.client.get('/analysis/calculations/data/')

    @task(2)
    def historical(self):
        self.client.get('/historical/')
        self.client.get('/api/historical/observations/')

    @task(1)
    def metrics_browser(self):
        self.client.get('/metrics/browser/')

    @task(1)
    def drought(self):
        self.client.get('/api/drought-prediction/')
        self.client.get('/analysis/spei-outlook/')

    @task(1)
    def sensors(self):
        self.client.get('/sensors/')
        self.client.get('/api/sensors/telemetry/')
