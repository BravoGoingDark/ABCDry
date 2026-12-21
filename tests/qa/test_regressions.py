"""Regression tests for bugs the QA run found (one test per bug)."""
import datetime as dt
import json

import pytest
from django.test import Client


@pytest.mark.django_db
def test_manual_climate_submit_computes_spi(seeded):
    """POST /api/submit-metrics/ with rainfall used to fail with 400 for every
    role: _calculate_and_save_spi imported physical_helpers with '..' (one
    package too high), so every manual climate row with rainfall was refused."""
    from django.contrib.auth.models import User
    from dashboard.models import ClimateMetrics, DroughtIndices, ObservationYear, Region

    import qa_seed
    region = Region.objects.get(pk=seeded['other_region'])
    year = ObservationYear.objects.get(pk=seeded['year'])
    qa_seed._climate_history(region, year, 800)       # SPI-12 needs > 1 year of months
    when = dt.date.today() - dt.timedelta(days=1)
    client = Client()
    client.force_login(User.objects.get(pk=seeded['users']['superadmin']))
    resp = client.post('/api/submit-metrics/', data=json.dumps({
        'metric_type': 'climate', 'region_id': region.pk, 'year_id': year.pk,
        'measurement_date': when.isoformat(), 'rainfall_mm': 3.3,
        'latitude': 36.8, 'longitude': 10.18}), content_type='application/json')
    assert resp.status_code < 400, resp.content[:300]
    assert ClimateMetrics.objects.filter(region=region, measurement_date=when, rainfall_mm=3.3).exists()
    row = DroughtIndices.objects.filter(region=region, measurement_date=when).first()
    assert row is not None, 'no DroughtIndices row written for the submitted day'
    assert row.spi_1month is not None


@pytest.mark.django_db
@pytest.mark.parametrize('username', ['a\x00b', '\ud800', ['x'], 7, None])
def test_farmer_login_rejects_odd_usernames_cleanly(seeded, username):
    """A NUL byte or lone surrogate in the username used to raise inside the DB
    driver / encoder and answer 500; it must be a plain 401."""
    resp = Client().post('/farmer/api/auth/login/', data=json.dumps({'username': username, 'password': 'x'},
                                                                     ensure_ascii=True),
                         content_type='application/json')
    assert resp.status_code == 401


@pytest.mark.django_db
@pytest.mark.parametrize('path', ['/farmer/api/me/', '/farmer/api/farms/', '/api/sensors/', '/assistant/chat/'])
def test_api_without_login_gets_json_401(seeded, path):
    """API paths used to answer an anonymous caller with a 302 to the HTML login
    page, which the mobile app cannot parse; they must say 401 in JSON."""
    resp = Client().get(path)
    assert resp.status_code == 401
    assert resp['Content-Type'].startswith('application/json')


@pytest.mark.django_db
def test_unmatched_api_url_gets_json_404(seeded):
    """A malformed id (/farmer/api/farms/%20/) matches no route; the 404 used to
    be Django's HTML page. API paths answer in JSON; pages keep the HTML 404."""
    client = Client(HTTP_AUTHORIZATION=f"Token {seeded['tokens']['farmer']}")
    resp = client.get('/farmer/api/farms/%20/')
    assert resp.status_code == 404
    assert resp['Content-Type'].startswith('application/json')
    page = Client().get('/no-such-page/')
    assert page.status_code in (302, 404)


def test_weather_outage_is_remembered_briefly(settings):
    """With Open-Meteo and every backup down, each farm screen used to pay the
    1 s retry pause again (twice per tasks call: 2 s, measured under load)."""
    from unittest import mock
    from django.core.cache import cache
    from dashboard.services import irrigation_schedule as irr
    cache.clear()
    with mock.patch('dashboard.services.weather_forecast.open_meteo_get', side_effect=OSError('down')) as om, \
            mock.patch('dashboard.services.weather_fallback.daily_water', side_effect=OSError('down')):
        assert irr.fetch_daily_water(36.81, 10.18) is None
        assert irr.fetch_daily_water(36.81, 10.18) is None
    assert om.call_count == 1
    cache.clear()


@pytest.mark.django_db
def test_app_login_is_throttled_after_repeated_failures(seeded):
    """DAST: 30 wrong passwords in a row were all answered 401 and the right
    password still worked right after (no throttling). Now the 11th try is 429,
    even with the right password, until the window ends."""
    from django.core.cache import cache
    cache.clear()
    from qa_seed import QA_PASSWORD
    c = Client()
    url = '/farmer/api/auth/login/'
    codes = [c.post(url, data=json.dumps({'username': 'qa_farmer2', 'password': f'bad-{i}'}),
                    content_type='application/json').status_code for i in range(10)]
    assert codes == [401] * 10
    ok = c.post(url, data=json.dumps({'username': 'qa_farmer2', 'password': QA_PASSWORD}),
                content_type='application/json')
    assert ok.status_code == 429
    other = c.post(url, data=json.dumps({'username': 'qa_farmer', 'password': QA_PASSWORD}),
                   content_type='application/json')
    assert other.status_code == 200          # other accounts are not affected
    cache.clear()


@pytest.mark.django_db
def test_web_login_same_message_for_unknown_user_and_throttle(seeded):
    """The web login said 'No account found with this username' for unknown
    names, so anyone could list accounts; and it was never throttled."""
    from django.core.cache import cache
    cache.clear()
    c = Client()
    a = c.post('/login/', {'username': 'qa_viewer', 'password': 'nope'})
    b = c.post('/login/', {'username': 'no-such-user-qa', 'password': 'nope'})
    assert a.status_code == b.status_code == 200
    msgs = lambda r: [str(m) for m in r.context['messages']]   # noqa: E731
    assert msgs(a) == msgs(b)
    for _ in range(9):
        c.post('/login/', {'username': 'qa_viewer', 'password': 'nope'})
    assert c.post('/login/', {'username': 'qa_viewer', 'password': 'nope'}).status_code == 429
    cache.clear()


@pytest.mark.django_db
@pytest.mark.parametrize('query', ['snap_date=https://example.invalid/e.php', 'snap_date=2023-13-45',
                                   'region_id=abc', 'region_id=999999'])
def test_calculations_page_rejects_bad_parameters_without_500(seeded, query):
    """Wapiti: any text in snap_date (and a non-numeric region_id) was an HTTP 500."""
    from django.contrib.auth.models import User
    c = Client(raise_request_exception=False)
    c.force_login(User.objects.get(pk=seeded['users']['viewer']))
    resp = c.get('/analysis/calculations/?' + query)
    assert resp.status_code in (200, 404), resp.status_code


@pytest.mark.django_db
def test_no_public_default_superuser_password_outside_debug(settings, monkeypatch):
    """post_migrate created superuser 'admin' with the password from the source
    file whenever DJANGO_SUPERUSER_PASSWORD was unset (seen in the QA database)."""
    from django.contrib.auth.models import User
    from dashboard.apps import create_default_superuser
    User.objects.filter(is_superuser=True).delete()
    monkeypatch.delenv('DJANGO_SUPERUSER_PASSWORD', raising=False)
    monkeypatch.setenv('DJANGO_SUPERUSER_USERNAME', 'qa-default-admin')
    settings.DEBUG = False
    create_default_superuser(sender=None)
    u = User.objects.get(username='qa-default-admin')
    assert u.is_superuser and not u.has_usable_password()


def test_api_server_error_is_json():
    """With the database down the app received Django's HTML 500 page."""
    from django.test import RequestFactory
    from agri_dashboard.urls import server_failed
    resp = server_failed(RequestFactory().get('/farmer/api/me/'))
    assert resp.status_code == 500 and resp['Content-Type'].startswith('application/json')
    html = server_failed(RequestFactory().get('/dashboard/'))
    assert html.status_code == 500 and not html['Content-Type'].startswith('application/json')
