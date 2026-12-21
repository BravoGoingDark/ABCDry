"""Seed data for the QA harness: one account per role, farms, a sensor and a
few metric rows. Used in-process by the pytest sweeps and, through
`python tests/qa/qa_seed.py`, to fill the live-server database.

The accounts are test accounts for local/throw-away databases only.
"""
import datetime as dt
import os
import random
import sys

QA_PASSWORD = 'qa-Local-Only-9f3!'   # test value, private test cluster only
ROLES = ('viewer', 'subadmin', 'superadmin', 'farmer', 'farmer2')
BOX = {'type': 'Polygon', 'coordinates': [[[9.60, 37.10], [9.61, 37.10], [9.61, 37.11], [9.60, 37.11]]]}
BOX2 = {'type': 'Polygon', 'coordinates': [[[9.62, 37.12], [9.63, 37.12], [9.63, 37.13], [9.62, 37.13]]]}


def seed(history_days=0):
    """Create (idempotently) everything the sweeps need; returns a dict of ids."""
    from django.contrib.auth.models import User
    from rest_framework.authtoken.models import Token

    from dashboard.models import (ClimateMetrics, CropType, Farm, FarmActivity, ObservationYear,
                                  Region, Sensor, SoilMetrics)
    from dashboard.services import farmer_service as fs
    from dashboard.views.utils import _seed_reference_data

    _seed_reference_data()
    home, _ = Region.objects.get_or_create(name='Bizerte')
    home.latitude, home.longitude, home.radius_km = 37.16, 9.66, 100
    home.save()
    other, _ = Region.objects.get_or_create(name='Tunisia')
    other.latitude, other.longitude, other.radius_km = 36.8, 10.18, 300
    other.save()
    year = ObservationYear.objects.get(label='2025')

    users = {}
    for name in ROLES:
        user, created = User.objects.get_or_create(username=f'qa_{name}', defaults={'email': f'qa_{name}@example.test'})
        if created or not user.check_password(QA_PASSWORD):
            user.set_password(QA_PASSWORD)
        user.is_superuser = name == 'superadmin'
        user.is_staff = name == 'superadmin'
        user.save()
        profile = user.profile
        profile.role = 'farmer' if name.startswith('farmer') else name
        profile.region = home if name == 'subadmin' else None
        profile.save()
        users[name] = user

    farms = {}
    for owner, box in (('farmer', BOX), ('farmer2', BOX2)):
        farm = Farm.objects.filter(owner=users[owner]).first() or Farm(owner=users[owner], name=f'QA {owner}')
        farm.crop, farm.sowing_date, farm.irrigated = 'wheat', dt.date(2026, 11, 1), True
        fs.apply_boundary(farm, box)
        farm.save()
        farms[owner] = farm
    activity = farms['farmer'].activities.first() or FarmActivity.objects.create(
        farm=farms['farmer'], kind='irrigation', status='done', date=dt.date.today() - dt.timedelta(days=3),
        amount_mm=20)

    sensor = Sensor.objects.filter(name='QA probe').first() or Sensor.objects.create(
        name='QA probe', sensor_type='custom', latitude=37.15, longitude=9.65, coverage_radius_km=5, region=home)
    sensor_other = Sensor.objects.filter(name='QA probe (other region)').first() or Sensor.objects.create(
        name='QA probe (other region)', sensor_type='custom', latitude=36.8, longitude=10.18,
        coverage_radius_km=5, region=other)
    soil = SoilMetrics.objects.filter(region=home).first() or SoilMetrics.objects.create(
        region=home, year=year, measurement_date=dt.date(2025, 6, 1), latitude=37.15, longitude=9.65)
    soil_other = SoilMetrics.objects.filter(region=other).first() or SoilMetrics.objects.create(
        region=other, year=year, measurement_date=dt.date(2025, 6, 1), latitude=36.8, longitude=10.18)
    if not ClimateMetrics.objects.filter(region=home).exists():
        ClimateMetrics.objects.create(region=home, year=year, measurement_date=dt.date(2025, 6, 1),
                                      rainfall_mm=12.5, temperature_mean_c=24.0)

    if history_days:
        _climate_history(home, year, history_days)

    tokens = {n: Token.objects.get_or_create(user=users[n])[0].key for n in ('farmer', 'farmer2')}
    CropType.objects.get_or_create(name='Blé (Durum)')
    return {
        'users': {k: v.pk for k, v in users.items()},
        'farm': farms['farmer'].pk, 'farm2': farms['farmer2'].pk, 'activity': activity.pk,
        'sensor': sensor.pk, 'sensor_other': sensor_other.pk, 'soil': soil.pk, 'soil_other': soil_other.pk,
        'home_region': home.pk, 'other_region': other.pk,
        'year': year.pk, 'tokens': tokens,
    }


def _climate_history(region, year, days):
    """Daily climate rows so the dashboard charts and aggregates have work to do."""
    from dashboard.models import ClimateMetrics
    have = ClimateMetrics.objects.filter(region=region).count()
    if have >= days:
        return
    rnd = random.Random(7)
    start = dt.date.today() - dt.timedelta(days=days)
    rows = [ClimateMetrics(region=region, year=year, measurement_date=start + dt.timedelta(days=i),
                           rainfall_mm=round(max(0.0, rnd.gauss(1.5, 4)), 1),
                           temperature_mean_c=round(18 + 8 * rnd.random(), 1))
            for i in range(days - have)]
    ClimateMetrics.objects.bulk_create(rows, batch_size=1000)


if __name__ == '__main__':
    sys.path[:0] = [os.path.dirname(__file__), os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))]
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'settings_qa')
    import django
    django.setup()
    import json
    print(json.dumps(seed(history_days=int(os.environ.get('QA_HISTORY_DAYS', '0')))))
