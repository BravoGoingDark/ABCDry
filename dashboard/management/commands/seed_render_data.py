"""Load the shared reference data (regions, climate grid, sensors...) into an
EMPTY database. Safe to run on every start: it does nothing once data exists,
and it never touches users."""
import gzip
import os
import tempfile

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand

from dashboard.models import (
    CropType, DataImportLog, DroughtGridForecast, Farm, GridCellClimate,
    IrrigationMethod, ObservationYear, Region, Sensor)

SEED = os.path.join(settings.BASE_DIR, 'data', 'render_seed.json.gz')


class Command(BaseCommand):
    help = 'Load data/render_seed.json.gz when the database has no grid climate data yet.'

    def handle(self, *args, **options):
        # A database that already holds grid data or farms is in use: leave it.
        if GridCellClimate.objects.exists() or Farm.objects.exists():
            self.stdout.write('seed_render_data: data already present, skipped.')
            return
        if not os.path.exists(SEED):
            self.stdout.write(self.style.WARNING(f'seed_render_data: {SEED} not found.'))
            return
        # Fresh database: migrations create a few default regions/crops whose ids
        # differ from the seed's, so clear the reference tables (never users).
        for model in (DataImportLog, DroughtGridForecast, Sensor, Region,
                      ObservationYear, CropType, IrrigationMethod):
            model.objects.all().delete()
        with gzip.open(SEED, 'rb') as src, tempfile.NamedTemporaryFile(
                suffix='.json', delete=False) as tmp:
            tmp.write(src.read())
        try:
            call_command('loaddata', tmp.name, verbosity=0)
        finally:
            os.unlink(tmp.name)
        self.stdout.write(self.style.SUCCESS(
            f'seed_render_data: loaded {Region.objects.count()} regions.'))
