"""Settings for the QA harness: the real settings, pointed at a throw-away
PostgreSQL cluster, a scratch static folder and a scratch log file, so test
servers never touch the developer's database, staticfiles/ or logs/.

    QA_DB_PORT      port of the private test cluster (default 55432)
    QA_DB_NAME      database name (default apwrs_qa)
    QA_SCRATCH      folder for static files and logs (default: <tmp>/apwrs-qa)
    QA_DEBUG        '1' to run with DEBUG=True (default: production-like False)
"""
import os
from pathlib import Path

os.environ.setdefault('DEBUG', 'True' if os.environ.get('QA_DEBUG') == '1' else 'False')
os.environ.setdefault('SECRET_KEY', 'qa-only-not-a-real-key-' + 'x' * 40)

from agri_dashboard.settings import *  # noqa: E402,F401,F403
from agri_dashboard import settings as _base  # noqa: E402

DEBUG = os.environ.get('QA_DEBUG') == '1'
ALLOWED_HOSTS = ['127.0.0.1', 'localhost', 'testserver']
SCRATCH = Path(os.environ.get('QA_SCRATCH') or Path(__import__('tempfile').gettempdir()) / 'apwrs-qa')
SCRATCH.mkdir(parents=True, exist_ok=True)

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.environ.get('QA_DB_NAME', 'apwrs_qa'),
        'USER': os.environ.get('QA_DB_USER', 'qa'),
        'PASSWORD': 'unused',
        'HOST': '127.0.0.1',
        'PORT': os.environ.get('QA_DB_PORT', '55432'),
        'ATOMIC_REQUESTS': True,
        'CONN_MAX_AGE': int(os.environ.get('QA_CONN_MAX_AGE', '600')),
        'CONN_HEALTH_CHECKS': True,
        'OPTIONS': {'connect_timeout': 5},
        'TEST': {'NAME': os.environ.get('QA_TEST_DB_NAME', 'test_apwrs_qa')},
    }
}

STATIC_ROOT = SCRATCH / 'staticfiles'
LOGGING = dict(_base.LOGGING)
LOGGING['handlers'] = dict(_base.LOGGING['handlers'])
LOGGING['handlers']['file'] = dict(_base.LOGGING['handlers']['file'],
                                   filename=str(SCRATCH / 'django-qa.log'))
# Plain-HTTP test clients (requests, Locust) do not send Secure cookies back,
# so instances driven by them run with QA_HTTP_COOKIES=1. The DAST instance
# keeps the production flags.
if os.environ.get('QA_HTTP_COOKIES') == '1':
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = False
# The local Ollama model is not part of the system under test.
ASSISTANT_LLM_ENABLED = False
RAG_AUTO_EMBED = False
