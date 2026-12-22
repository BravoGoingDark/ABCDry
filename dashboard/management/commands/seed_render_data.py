"""Make the database's reference data (regions, climate grid, sensors, crops,
forecasts...) match data/render_seed.json.gz.

Runs once per seed version: a marker table remembers the seed's hash, so a
restart does nothing and a new seed file replaces the old reference data.
Users, profiles and farms are never touched."""
import gzip
import hashlib
import os
import tempfile

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import connection

SEED = os.path.join(settings.BASE_DIR, 'data', 'render_seed.json.gz')
MARKER = 'dashboard_seed_marker'


def seed_hash():
    with open(SEED, 'rb') as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def _marker_get():
    with connection.cursor() as cur:
        cur.execute(f'CREATE TABLE IF NOT EXISTS {MARKER} (k varchar(20) PRIMARY KEY, v varchar(80))')
        cur.execute(f"SELECT v FROM {MARKER} WHERE k = 'seed'")
        row = cur.fetchone()
    return row[0] if row else None


def _marker_set(value):
    with connection.cursor() as cur:
        cur.execute(f"DELETE FROM {MARKER} WHERE k = 'seed'")
        cur.execute(f"INSERT INTO {MARKER} (k, v) VALUES ('seed', %s)", [value])


def run(force=False):
    """Load the seed if this database has not got this version (or if the marker
    says so but the forecast / grid tables are empty). Returns a status."""
    from dashboard.models import (
        CropType, DataImportLog, DroughtGridForecast, GridCellClimate,
        IrrigationMethod, ObservationYear, Region, Sensor)
    if not os.path.exists(SEED):
        return 'no seed file'
    digest = seed_hash()[:64]
    if not force and _marker_get() == digest:
        # Trust the marker only while the data it vouches for is really there.
        if (Region.objects.exists() and DroughtGridForecast.objects.exists()
                and GridCellClimate.objects.exists()):
            return 'already loaded'
    # Reference data only. Deleting regions never deletes farms (SET_NULL).
    for model in (GridCellClimate, DataImportLog, DroughtGridForecast, Sensor,
                  Region, ObservationYear, CropType, IrrigationMethod):
        model.objects.all().delete()
    with gzip.open(SEED, 'rb') as src, tempfile.NamedTemporaryFile(
            suffix='.json', delete=False) as tmp:
        tmp.write(src.read())
    try:
        call_command('loaddata', tmp.name, verbosity=0)
    finally:
        os.unlink(tmp.name)
    _marker_set(digest)
    return f'loaded {Region.objects.count()} regions'


class Command(BaseCommand):
    help = 'Load data/render_seed.json.gz once per version (never touches users).'

    def add_arguments(self, parser):
        parser.add_argument('--force', action='store_true',
                            help='Reload even if the marker matches.')

    def handle(self, *args, **options):
        self.stdout.write(f'seed_render_data: {run(force=options["force"])}.')
