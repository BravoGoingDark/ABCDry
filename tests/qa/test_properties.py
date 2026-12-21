"""Property-based tests (Hypothesis) for pure helpers and request parsers.

No database: these run in milliseconds and explore thousands of inputs.
"""
import math

import pytest
from hypothesis import HealthCheck, given, settings, strategies as st

from dashboard.prediction_engine import physical_helpers as ph
from dashboard.services import cdi
from dashboard.services import farmer_service as fs
from dashboard.views import farmer_views as fv
from dashboard.views import utils as vu

settings.register_profile('qa', max_examples=400, deadline=None,
                          suppress_health_check=[HealthCheck.too_slow])
settings.load_profile('qa')

lat = st.floats(min_value=-89.9, max_value=89.9, allow_nan=False)
lon = st.floats(min_value=-179.9, max_value=179.9, allow_nan=False)
# Anything a JSON body can hold.
json_value = st.recursive(
    st.none() | st.booleans() | st.integers(-10**6, 10**6)
    | st.floats(allow_nan=False, allow_infinity=False) | st.text(max_size=20),
    lambda children: st.lists(children, max_size=3) | st.dictionaries(st.text(max_size=8), children, max_size=3),
    max_leaves=6)


# ---------------------------------------------------------------- geometry
@given(lat, lon, lat, lon)
def test_haversine_symmetric_and_bounded(a, b, c, d):
    d1 = vu._haversine_distance(a, b, c, d)
    d2 = vu._haversine_distance(c, d, a, b)
    assert d1 >= 0
    assert math.isclose(d1, d2, rel_tol=1e-9, abs_tol=1e-9)
    assert d1 <= math.pi * 6371 + 1e-6


@given(lat, lon, lat, lon)
def test_two_haversine_implementations_agree(a, b, c, d):
    assert math.isclose(vu._haversine_distance(a, b, c, d), fs.haversine_km(a, b, c, d),
                        rel_tol=1e-6, abs_tol=1e-6)


@given(st.floats(min_value=-1e6, max_value=1e6, allow_nan=False))
def test_compass_is_periodic_and_valid(deg):
    point = vu._degree_to_compass(deg)
    assert point in {"N", "NE", "E", "SE", "S", "SO", "O", "NO"}
    assert point == vu._degree_to_compass(deg + 360)


@given(st.lists(st.floats(min_value=-1e9, max_value=1e9, allow_nan=False), min_size=1, max_size=50))
def test_normalize_range(values):
    out = vu._normalize(values)
    assert len(out) == len(values)
    assert all(-1e-9 <= v <= 100 + 1e-9 for v in out)


@st.composite
def boxes(draw):
    """An axis-aligned parcel of 10 m - 5 km a side somewhere in Tunisia."""
    la = draw(st.floats(min_value=30.0, max_value=37.5))
    lo = draw(st.floats(min_value=7.5, max_value=11.5))
    dla = draw(st.floats(min_value=1e-4, max_value=0.045))
    dlo = draw(st.floats(min_value=1e-4, max_value=0.055))
    ring = [[lo, la], [lo + dlo, la], [lo + dlo, la + dla], [lo, la + dla]]
    if draw(st.booleans()):
        ring.reverse()
    return {'type': 'Polygon', 'coordinates': [ring]}, (la, lo, dla, dlo)


@given(boxes())
def test_polygon_area_and_centroid(box):
    poly, (la, lo, dla, dlo) = box
    clean = fs.clean_polygon(poly)
    ring = clean['coordinates'][0]
    assert ring[0] == ring[-1] and len(ring) == 5
    area_ha, clat, clon = fs.polygon_area_centroid(clean)
    # centroid of a rectangle is its centre
    assert math.isclose(clat, la + dla / 2, abs_tol=1e-5)
    assert math.isclose(clon, lo + dlo / 2, abs_tol=1e-5)
    # area matches the spherical-rectangle estimate to < 1 %
    expect = (math.radians(dla) * 6371000) * (math.radians(dlo) * 6371000 * math.cos(math.radians(la + dla / 2))) / 1e4
    assert area_ha > 0
    assert math.isclose(area_ha, expect, rel_tol=0.01)


@given(json_value)
def test_clean_polygon_rejects_garbage_cleanly(value):
    """Any JSON value is either a valid polygon or a FarmGeometryError (never a 500)."""
    try:
        fs.clean_polygon(value)
    except fs.FarmGeometryError:
        pass


# ---------------------------------------------------------------- physics
texture = st.floats(min_value=0, max_value=100, allow_nan=False)


@given(texture, texture, texture, st.floats(min_value=0, max_value=8))
def test_field_capacity_above_wilting_point(sand, clay, silt, om):
    if sand + clay + silt <= 1:
        return
    fc = ph.calculate_field_capacity(sand, clay, silt, om)
    wp = ph.calculate_wilting_point(sand, clay, silt, om)
    assert 0 <= wp and 0 < fc < 100
    # Saxton & Rawls cross over (FC < WP) above ~75 % clay with 8 % OM or
    # ~95 % clay with 2.5 % OM: outside the fitted range. Callers already skip
    # AWC when fc <= wp; within <= 60 % clay the order must hold.
    if clay / (sand + clay + silt) <= 0.6:
        assert wp < fc


@given(st.floats(min_value=-5, max_value=45), st.floats(min_value=0, max_value=20),
       st.floats(min_value=0.5, max_value=32), st.floats(min_value=5, max_value=100),
       st.floats(min_value=0, max_value=15), st.floats(min_value=-60, max_value=60),
       st.integers(min_value=1, max_value=366))
def test_fao56_et0_finite_and_non_negative(tmax, spread, rs, rh, wind, latitude, doy):
    et0 = ph.fao56_et0(tmax, tmax - spread, rs, rh, wind, latitude, doy)
    assert math.isfinite(et0) and 0 <= et0 < 25


@given(st.floats(min_value=0, max_value=1), st.lists(st.floats(min_value=0, max_value=1), min_size=1, max_size=30))
def test_vci_in_range(current, history):
    assert 0 <= ph.calculate_vci(current, history) <= 100


@given(st.none() | st.floats(allow_nan=True, allow_infinity=False),
       st.none() | st.floats(-5, 5), st.none() | st.floats(-5, 5))
def test_cdi_classify_total(spi, soil, veg):
    out = cdi.classify(spi, soil, veg)
    assert out is None or out in cdi.CLASSES


# ---------------------------------------------------------------- request parsers
@given(st.dictionaries(st.sampled_from(['kind', 'status', 'date', 'amount_mm', 'task_key', 'note', 'x']),
                       json_value, max_size=6))
def test_parse_activity_never_raises(data):
    """Bad JSON from the phone must become a 400 message, not a 500."""
    fields, error = fv._parse_activity(data)
    assert (fields is None) != (error is None)


@given(st.dictionaries(st.sampled_from(['name', 'crop', 'sowing_date', 'irrigated', 'water_supply_mm',
                                        'irrigation_method', 'irrigation_flow_m3h',
                                        'last_irrigation_date']),
                       json_value, max_size=8))
def test_apply_fields_never_raises(data):
    from dashboard.models import Farm
    farm = Farm(name='x')
    error = fv._apply_fields(farm, data)
    assert error is None or isinstance(error, str)


@pytest.mark.parametrize('payload', [
    {'kind': []}, {'kind': 'irrigation', 'status': {}}, {'crop': ['wheat']}, {'name': 5},
    {'irrigation_method': []}, {'kind': 'irrigation', 'amount_mm': float('nan')},
    {'water_supply_mm': float('nan')}, {'irrigation_flow_m3h': [1]},
])
def test_known_bad_inputs_are_rejected(payload):
    """Regression cases found by the properties above (all used to raise)."""
    from dashboard.models import Farm
    fields, error = fv._parse_activity(payload)
    assert (fields is None) != (error is None)
    error = fv._apply_fields(Farm(name='x'), payload)
    assert error is None or isinstance(error, str)


def test_activity_correction_keeps_stored_decimal_amount():
    """PATCH merges the stored Decimal amount back in; it must still parse."""
    from decimal import Decimal
    fields, error = fv._parse_activity({'kind': 'irrigation', 'amount_mm': Decimal('25.0')})
    assert error is None and fields['amount_mm'] == Decimal('25.0')
