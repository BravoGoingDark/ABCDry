import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
ARTIFACTS = Path(os.environ.get('QA_ARTIFACTS') or (HERE / 'artifacts'))

# In-process tests must not reach Open-Meteo, Earth Engine or tile hosts either.
if 'qa_offline_guard' not in sys.modules:
    import importlib.util
    _spec = importlib.util.spec_from_file_location('qa_offline_guard', HERE / 'offline' / 'sitecustomize.py')
    _guard = importlib.util.module_from_spec(_spec)
    sys.modules['qa_offline_guard'] = _guard
    _spec.loader.exec_module(_guard)   # installs the guard


@pytest.fixture(scope='session')
def artifacts_dir():
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    return ARTIFACTS


@pytest.fixture(scope='session')
def seeded(django_db_setup, django_db_blocker):
    """Seed once per session; tests that mutate run inside their own transaction."""
    from qa_seed import seed
    with django_db_blocker.unblock():
        return seed()
