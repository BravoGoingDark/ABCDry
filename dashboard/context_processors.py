import json
from types import SimpleNamespace

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.utils.functional import SimpleLazyObject
from django.utils.translation import gettext as _

from .models import Region, Sensor
from .views.utils import _navbar_lakes


def _default_region(regions):
    """Same default the overview's RiskSimulationForm picks."""
    by_name = {r.name.lower(): r for r in regions}
    return by_name.get("ichkeul") or by_name.get("bizerte") or (regions[0] if regions else None)


def _country_options(regions):
    """The navbar's only country: Tunisia. Every record (climate, drought, farms) sits
    under the Ichkeul region, so that region's id is what the option carries."""
    region = _default_region(regions)
    return [SimpleNamespace(pk=region.pk, name=_("Tunisia"))] if region else []


def navbar(request):
    """Region/Lake data for the shared navbar on pages other than the overview.

    Lazy, so the query only runs on templates that actually render the navbar.
    """
    regions = SimpleLazyObject(lambda: list(Region.objects.order_by("name")))
    return {
        "allow_signup": settings.ALLOW_SIGNUP,
        "password_reset_enabled": settings.PASSWORD_RESET_ENABLED,
        "navbar_regions": SimpleLazyObject(lambda: _country_options(regions)),
        "navbar_default_region": SimpleLazyObject(lambda: _default_region(regions)),
        "navbar_lakes_json": SimpleLazyObject(lambda: json.dumps(_navbar_lakes(), cls=DjangoJSONEncoder)),
        # Sidebar badge on every page: the active sensors actually registered.
        "sidebar_sensor_count": SimpleLazyObject(lambda: Sensor.objects.filter(is_active=True).count()),
    }
