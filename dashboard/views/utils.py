import math
import re
import datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import Q
from django.shortcuts import redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _

from ..forms import (
    SoilMetricsForm,
    ClimateMetricsForm,
    DroughtIndicesForm,
    AgriculturalMetricsForm,
    RemoteSensingMetricsForm,
    HydrologyMetricsForm,
)
from ..models import (
    CropType,
    IrrigationMethod,
    ObservationYear,
    Region,
    SoilMetrics,
    ClimateMetrics,
    DroughtIndices,
    AgriculturalMetrics,
    RemoteSensingMetrics,
    HydrologyMetrics,
    GridCellClimate,
    BasinDailyClimate,
    SoilProbeReading,
    DroughtGridForecast,
)


# ============== MODEL & METRICS REGISTRY ==============

MODEL_MAP = {
    'SoilMetrics': SoilMetrics,
    'ClimateMetrics': ClimateMetrics,
    'DroughtIndices': DroughtIndices,
    'RemoteSensingMetrics': RemoteSensingMetrics,
    'HydrologyMetrics': HydrologyMetrics,
    'AgriculturalMetrics': AgriculturalMetrics,
}

# METRICS_REGISTRY: (key, model_name, field_name, label, unit, category)
METRICS_REGISTRY = [
    # Soil Metrics
    ('soil_moisture', 'SoilMetrics', 'moisture_content_percent', _('Soil Moisture'), '%', _('Soil')),
    ('soil_sand', 'SoilMetrics', 'sand_ratio', _('Sand Ratio'), '%', _('Soil')),
    ('soil_clay', 'SoilMetrics', 'clay_ratio', _('Clay Ratio'), '%', _('Soil')),
    ('soil_silt', 'SoilMetrics', 'silt_ratio', _('Silt Ratio'), '%', _('Soil')),
    ('soil_root_zone', 'SoilMetrics', 'root_zone_depth_mm', _('Root Zone Depth'), 'mm', _('Soil')),
    ('soil_organic', 'SoilMetrics', 'organic_matter_percent', _('Organic Matter'), '%', _('Soil')),
    ('soil_infiltration', 'SoilMetrics', 'infiltration_rate_mmhr', _('Infiltration Rate'), 'mm/hr', _('Soil')),
    ('soil_fc', 'SoilMetrics', 'field_capacity_percent', _('Field Capacity'), '%', _('Soil')),
    ('soil_wp', 'SoilMetrics', 'wilting_point_percent', _('Wilting Point'), '%', _('Soil')),
    ('soil_salinity', 'SoilMetrics', 'salinity_ece_dsm', _('Salinity'), 'dS/m', _('Soil')),
    ('soil_ph', 'SoilMetrics', 'ph_level', _('pH Level'), '', _('Soil')),
    
    # Climate Metrics
    ('climate_rainfall', 'ClimateMetrics', 'rainfall_mm', _('Rainfall'), 'mm', _('Climate')),
    ('climate_temp_max', 'ClimateMetrics', 'temperature_max_c', _('Max Temperature'), '°C', _('Climate')),
    ('climate_temp_min', 'ClimateMetrics', 'temperature_min_c', _('Min Temperature'), '°C', _('Climate')),
    ('climate_temp_mean', 'ClimateMetrics', 'temperature_mean_c', _('Mean Temperature'), '°C', _('Climate')),
    ('climate_humidity', 'ClimateMetrics', 'relative_humidity_percent', _('Relative Humidity'), '%', _('Climate')),
    ('climate_wind', 'ClimateMetrics', 'wind_speed_ms', _('Wind Speed'), 'm/s', _('Climate')),
    ('climate_solar', 'ClimateMetrics', 'solar_radiation_mjm2day', _('Solar Radiation'), 'MJ/m²/day', _('Climate')),
    ('climate_et0', 'ClimateMetrics', 'evapotranspiration_et0_mmday', _('Reference ET (ET0)'), 'mm/day', _('Climate')),
    ('climate_etc', 'ClimateMetrics', 'evapotranspiration_etc_mmday', _('Crop ET (ETc)'), 'mm/day', _('Climate')),
    
    # Drought Indices
    ('drought_spi_1m', 'DroughtIndices', 'spi_1month', _('SPI 1-Month'), '', _('Drought')),
    ('drought_spi_3m', 'DroughtIndices', 'spi_3month', _('SPI 3-Month'), '', _('Drought')),
    ('drought_spi_12m', 'DroughtIndices', 'spi_12month', _('SPI 12-Month'), '', _('Drought')),
    ('drought_spei_1m', 'DroughtIndices', 'spei_1month', _('SPEI 1-Month'), '', _('Drought')),
    ('drought_spei_3m', 'DroughtIndices', 'spei_3month', _('SPEI 3-Month'), '', _('Drought')),
    ('drought_spei_12m', 'DroughtIndices', 'spei_12month', _('SPEI 12-Month'), '', _('Drought')),
    ('drought_pdsi', 'DroughtIndices', 'pdsi_value', _('PDSI'), '', _('Drought')),
    
    # Agricultural Metrics
    ('agri_growth_stage', 'AgriculturalMetrics', 'growth_stage', _('Growth Stage'), '', _('Agriculture')),
    ('agri_kc', 'AgriculturalMetrics', 'crop_coefficient_kc', _('Crop Coefficient (Kc)'), '', _('Agriculture')),
    ('agri_water_req', 'AgriculturalMetrics', 'crop_water_requirement_mmday', _('Water Requirement'), 'mm/day', _('Agriculture')),
    ('agri_yield_reduction', 'AgriculturalMetrics', 'yield_reduction_factor', _('Yield Reduction Factor'), '', _('Agriculture')),
    ('agri_irr_efficiency', 'AgriculturalMetrics', 'irrigation_efficiency_percent', _('Irrigation Efficiency'), '%', _('Agriculture')),
    ('agri_water_applied', 'AgriculturalMetrics', 'water_applied_mm', _('Water Applied'), 'mm', _('Agriculture')),
    ('agri_leaf_temp', 'AgriculturalMetrics', 'leaf_temperature_c', _('Leaf Temperature'), '°C', _('Agriculture')),
    ('agri_stomatal', 'AgriculturalMetrics', 'stomatal_conductance', _('Stomatal Conductance'), '', _('Agriculture')),
    
    # Remote Sensing Metrics
    ('rs_ndvi', 'RemoteSensingMetrics', 'ndvi', _('NDVI'), '', _('Remote Sensing')),
    ('rs_ndwi', 'RemoteSensingMetrics', 'ndwi', _('NDWI'), '', _('Remote Sensing')),
    ('rs_lst', 'RemoteSensingMetrics', 'land_surface_temperature_c', _('Land Surface Temperature'), '°C', _('Remote Sensing')),
    ('rs_soil_moisture', 'RemoteSensingMetrics', 'satellite_soil_moisture_percent', _('Soil Moisture (Satellite)'), '%', _('Remote Sensing')),
    ('rs_vci', 'RemoteSensingMetrics', 'vegetation_condition_index', _('Vegetation Condition Index'), '', _('Remote Sensing')),
    ('rs_sebal_et', 'RemoteSensingMetrics', 'evapotranspiration_sebal_mmday', _('ET (SEBAL)'), 'mm/day', _('Remote Sensing')),
    
    # Hydrology Metrics
    ('hydro_precipitation', 'HydrologyMetrics', 'precipitation_mm', _('Precipitation'), 'mm', _('Hydrology')),
    ('hydro_et', 'HydrologyMetrics', 'evapotranspiration_mm', _('Evapotranspiration'), 'mm', _('Hydrology')),
    ('hydro_gw_depth', 'HydrologyMetrics', 'groundwater_depth_m', _('Groundwater Depth'), 'm', _('Hydrology')),
    ('hydro_runoff', 'HydrologyMetrics', 'runoff_mm', _('Runoff'), 'mm', _('Hydrology')),
    ('hydro_river_flow', 'HydrologyMetrics', 'river_flow_m3s', _('River Flow'), 'm³/s', _('Hydrology')),
    ('hydro_reservoir', 'HydrologyMetrics', 'reservoir_storage_m3', _('Reservoir Storage'), 'm³', _('Hydrology')),
    ('hydro_irr_supply', 'HydrologyMetrics', 'irrigation_supply_available_m3', _('Irrigation Supply'), 'm³', _('Hydrology')),
    ('hydro_soil_deficit', 'HydrologyMetrics', 'soil_water_deficit_index_mm', _('Soil Water Deficit'), 'mm', _('Hydrology')),
    ('hydro_water_balance', 'HydrologyMetrics', 'water_balance_percent', _('Water Balance'), '%', _('Hydrology')),
]

TEMPLATE_COLUMNS = {
    'soil': [
        'region', 'year', 'measurement_date', 'latitude', 'longitude', 'subregion',
        'moisture_content_percent',
        'sand_ratio',
        'clay_ratio',
        'silt_ratio',
        'root_zone_depth_mm',
        'organic_matter_percent',
        'infiltration_rate_mmhr',
        'field_capacity_percent',
        'wilting_point_percent',
        'salinity_ece_dsm',
        'ph_level',
    ],
    'climate': [
        'region', 'year', 'measurement_date', 'latitude', 'longitude', 'subregion',
        'rainfall_mm',
        'rainfall_source',
        'seasonal_rainfall_variability',
        'temperature_max_c',
        'temperature_min_c',
        'temperature_mean_c',
        'relative_humidity_percent',
        'wind_speed_ms',
        'solar_radiation_mjm2day',
        'evapotranspiration_et0_mmday',
        'evapotranspiration_etc_mmday',
    ],
    'drought': [
        'region', 'year', 'measurement_date', 'latitude', 'longitude', 'subregion',
        'spi_1month',
        'spi_3month',
        'spi_12month',
        'spei_1month',
        'spei_3month',
        'spei_12month',
        'pdsi_value',
        'drought_severity_class',
    ],
    'agricultural': [
        'region', 'year', 'measurement_date', 'crop', 'latitude', 'longitude', 'subregion',
        'growth_stage',
        'crop_coefficient_kc',
        'crop_water_requirement_mmday',
        'yield_reduction_factor',
        'irrigation_method',
        'irrigation_efficiency_percent',
        'water_applied_mm',
        'leaf_temperature_c',
        'stomatal_conductance',
    ],
    'remote_sensing': [
        'region', 'year', 'measurement_date', 'latitude', 'longitude', 'subregion',
        'ndvi',
        'ndwi',
        'land_surface_temperature_c',
        'satellite_soil_moisture_percent',
        'satellite_source',
        'vegetation_condition_index',
        'evapotranspiration_sebal_mmday',
    ],
    'hydrology': [
        'region', 'year', 'measurement_date', 'latitude', 'longitude', 'subregion',
        'precipitation_mm',
        'evapotranspiration_mm',
        'groundwater_depth_m',
        'runoff_mm',
        'river_flow_m3s',
        'reservoir_storage_m3',
        'irrigation_supply_available_m3',
        'soil_water_deficit_index_mm',
        'water_balance_percent',
    ],
}


# ============== METRIC BROWSER ==============

METRIC_BROWSER_CONFIGS = {
    "soil": {
        "title": "Soil Metrics",
        "model": SoilMetrics,
        "form": SoilMetricsForm,
        "select_related": ("region", "year"),
        "add_url": "dashboard:add_soil_metrics",
        "export_type": "soil",
    },
    "climate": {
        "title": "Climate Metrics",
        "model": ClimateMetrics,
        "form": ClimateMetricsForm,
        "select_related": ("region", "year"),
        "add_url": "dashboard:add_climate_metrics",
        "export_type": "climate",
    },
    "drought": {
        "title": "Drought Indices",
        "model": DroughtIndices,
        "form": DroughtIndicesForm,
        "select_related": ("region", "year"),
        "add_url": "dashboard:add_drought_indices",
        "export_type": "drought",
    },
    "agricultural": {
        "title": "Agricultural Metrics",
        "model": AgriculturalMetrics,
        "form": AgriculturalMetricsForm,
        "select_related": ("region", "year", "crop", "irrigation_method"),
        "add_url": "dashboard:add_agricultural_metrics",
        "export_type": "agricultural",
    },
    "remote_sensing": {
        "title": "Remote Sensing Metrics",
        "model": RemoteSensingMetrics,
        "form": RemoteSensingMetricsForm,
        "select_related": ("region", "year"),
        "add_url": "dashboard:add_remote_sensing_metrics",
        "export_type": "remote_sensing",
    },
    "hydrology": {
        "title": "Hydrology Metrics",
        "model": HydrologyMetrics,
        "form": HydrologyMetricsForm,
        "select_related": ("region", "year"),
        "add_url": "dashboard:add_hydrology_metrics",
        "export_type": "hydrology",
    },
}


# Filled by the automatic updates. Shown on the metrics page but kept out of
# METRIC_BROWSER_CONFIGS on purpose: the edit and delete views (also "Delete
# All Data") act on that dictionary only, so these can never be erased there.
# columns: (header, attribute path, decimals or None).
VIEW_ONLY_BROWSER_CONFIGS = {
    "grid_climate": {
        "title": "Basin Grid Climate (monthly)",
        "model": GridCellClimate,
        "order_by": ("-month", "cell"),
        "date_field": "month",
        "basin_only": True,
        "columns": (
            ("Grid Cell", "cell", None), ("Month", "month", None), ("Rain (mm)", "precip_mm", 1),
            ("Tmax (°C)", "tmax_c", 1), ("Tmin (°C)", "tmin_c", 1), ("Tmean (°C)", "tmean_c", 1),
            ("Dew Point (°C)", "tdew_c", 1), ("Wind 10 m (m/s)", "wind_ms", 1),
            ("Solar (MJ/m²/day)", "solar_mj", 1), ("Soil Moisture (m³/m³)", "soil_moisture", 3),
            ("ERA5 Rain (mm)", "precip_era5_mm", 1), ("Provisional Rain", "provisional", None),
        ),
    },
    "daily_climate": {
        "title": "Basin Climate (daily)",
        "model": BasinDailyClimate,
        "order_by": ("-day",),
        "date_field": "day",
        "basin_only": True,
        "columns": (
            ("Day", "day", None), ("Rain (mm)", "rain_mm", 1), ("Rain Source", "rain_source", None),
            ("Tmax (°C)", "tmax_c", 1), ("Tmin (°C)", "tmin_c", 1), ("Tmean (°C)", "tmean_c", 1),
            ("Humidity (%)", "rh_pct", 0), ("Wind 10 m (m/s)", "wind_ms", 1),
            ("Solar (MJ/m²/day)", "solar_mj", 1), ("ET0 (mm)", "et0_mm", 1),
            ("Soil Moisture (m³/m³)", "soil_moisture", 3), ("Weather Source", "weather_source", None),
        ),
    },
    "soil_probe": {
        "title": "Soil Probe Readings",
        "model": SoilProbeReading,
        "select_related": ("sensor",),
        "order_by": ("-measured_at", "-id"),
        "date_field": "measured_at",
        "region_path": "sensor__region_id",
        "columns": (
            ("Probe", "sensor__name", None), ("Measured At", "measured_at", None),
            ("Moisture, Shallow (%)", "moisture_1", 1), ("Moisture, Middle (%)", "moisture_2", 1),
            ("Moisture, Deep (%)", "moisture_3", 1), ("Soil Temperature (°C)", "soil_temp_c", 1),
        ),
    },
    "grid_forecast": {
        "title": "Drought Forecast Runs",
        "model": DroughtGridForecast,
        "order_by": ("-issue_month",),
        "date_field": "issue_month",
        "basin_only": True,
        "columns": (
            ("Issue Month", "issue_month", None), ("Generated At", "generated_at", None),
            ("Model Version", "model_version", None),
        ),
    },
}

BROWSER_PAGE_SIZE = 25


# ============== REFERENCE DATA SEEDING ==============

def _seed_reference_data():
    """Seed reference data regions, crops, irrigation methods, and observation years."""
    from django.contrib.auth.models import User

    # Seed reference regions
    for region_name in ["Tunisia", "Morocco", "Algeria", "Bizerte"]:
        Region.objects.get_or_create(name=region_name)

    # Seed reference crops
    for crop_name in ["Blé (Durum)", "Olives", "Tomates", "Orge"]:
        CropType.objects.get_or_create(name=crop_name)

    # Seed reference irrigation methods
    for irr_name in [
        "Irrigation au goutte-à-goutte",
        "Asperseurs",
        "Alimenté par la pluie",
    ]:
        IrrigationMethod.objects.get_or_create(name=irr_name)

    # Seed observation years
    for year_label in ["2026", "2025", "2024", "2023", "2022", "2020 - 2024", "2015 - 2019"]:
        ObservationYear.objects.get_or_create(label=year_label)

    # Ensure admin user has a profile
    User.objects.get_or_create(username='admin', defaults={'is_staff': True, 'is_superuser': True})


# ============== RBAC HELPERS ==============

def _is_admin_user(user):
    """Check if user is a superadmin (Django superusers always are)."""
    if getattr(user, 'is_superuser', False) and user.is_active:
        return True
    profile = getattr(user, 'profile', None)
    if profile:
        return profile.role == "superadmin"
    return False


def _is_subadmin_user(user):
    """Check if user is a subadmin."""
    profile = getattr(user, 'profile', None)
    if profile:
        return profile.role == "subadmin"
    return False


def _is_viewer_user(user):
    """Check if user is a viewer."""
    profile = getattr(user, 'profile', None)
    if profile:
        return profile.role == "viewer"
    return False


def _deny_admin_access(request):
    """Helper to return an error response for non-admin users."""
    messages.error(request, _("You do not have permission to access the admin panel."))
    return redirect(reverse('dashboard:home'))


def _deny_data_access(request):
    """Redirect users without data mutation permission."""
    messages.error(request, _('You do not have permission to modify data.'))
    return redirect('dashboard:dashboard')


def _user_can_access_region(user, region_id):
    """Check if a subadmin can access the given region."""
    if _is_admin_user(user):
        return True
    if _is_subadmin_user(user):
        return str(user.profile.region_id) == str(region_id)
    return False


def _check_data_permission(request, region_id=None):
    """Check if user can mutate data.
    - Viewer: always denied
    - Subadmin: allowed only if region_id matches their assigned region
    - Superadmin: always allowed
    """
    if not request.user.is_authenticated:
        return False
    if _is_admin_user(request.user):
        return True
    profile = getattr(request.user, 'profile', None)
    if not profile:
        return False
    if profile.is_viewer():
        return False
    if profile.is_superadmin():
        return True
    if profile.is_subadmin():
        if region_id is not None:
            return str(profile.region_id) == str(region_id)
        return True
    return False


# ============== COORDINATE VALIDATION ==============

def _haversine_distance(lat1, lon1, lat2, lon2):
    """Calculate distance in km between two lat/lng pairs (Haversine formula)."""
    R = 6371
    dlat = math.radians(float(lat2) - float(lat1))
    dlon = math.radians(float(lon2) - float(lon1))
    a = math.sin(dlat / 2) ** 2 + math.cos(math.radians(float(lat1))) * math.cos(math.radians(float(lat2))) * math.sin(dlon / 2) ** 2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
    return R * c


def _validate_coordinates_for_region(region, latitude, longitude):
    """Check if lat/lng falls within the region's radius from its center.
    Returns (is_valid: bool, error_message: str or None).
    """
    if not region.latitude or not region.longitude:
        return True, None
    if latitude is None or longitude is None:
        return False, _('Latitude and longitude are required.')
    try:
        lat = float(latitude)
        lng = float(longitude)
    except (TypeError, ValueError):
        return False, _('Invalid latitude or longitude values.')
    if not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
        return False, _('Latitude must be between -90 and 90, longitude between -180 and 180.')
    distance = _haversine_distance(region.latitude, region.longitude, lat, lng)
    radius = float(region.radius_km) if region.radius_km else 100.0
    if distance > radius:
        return False, _('Coordinates are {:.0f} km from the center of {}, which exceeds the {:.0f} km limit.').format(distance, region.name, radius)
    return True, None


# ============== METRIC BROWSER HELPERS ==============

def _metric_browser_value(value):
    if value is None or value == "":
        return "\u2014"
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d")
    return str(value)


def _build_browser_row(obj):
    values = []
    search_bits = []
    latitude = getattr(obj, "latitude", None)
    longitude = getattr(obj, "longitude", None)
    point_key = ""
    if latitude is not None and longitude is not None:
        try:
            point_key = f"{float(latitude):.6f},{float(longitude):.6f}"
        except (TypeError, ValueError):
            point_key = f"{latitude},{longitude}"

    for field in obj._meta.fields:
        display = _metric_browser_value(getattr(obj, field.name))
        values.append(display)
        search_bits.append(display.lower())

    return {
        "pk": obj.pk,
        "values": values,
        "search_text": " ".join(search_bits).lower(),
        "filters": {
            "region_id": getattr(obj, "region_id", ""),
            "year_id": getattr(obj, "year_id", ""),
            "crop_id": getattr(obj, "crop_id", ""),
            "point_key": point_key,
        },
    }


def _browser_filters(params):
    """The metrics page filters from the query string; invalid values are ignored."""
    def number(name):
        text = params.get(name, "")
        return int(text) if text.isascii() and text.isdigit() and len(text) < 10 else None

    point = None
    try:
        lat, lon = (Decimal(part) for part in params.get("point", "").split(","))
        if abs(lat) <= 90 and abs(lon) <= 180:
            point = (lat, lon)
    except (ValueError, InvalidOperation):
        pass
    table = params.get("table", "")
    known = table in METRIC_BROWSER_CONFIGS or table in VIEW_ONLY_BROWSER_CONFIGS
    return {
        "table": table if known else "",
        "region": number("region"),
        "year": ObservationYear.objects.filter(pk=number("year") or 0).first(),
        "crop": number("crop"),
        "point": point,
        "q": params.get("q", "").replace("\x00", "").strip()[:100],
    }


def _browser_search(queryset, paths, text):
    match = Q()
    for path in paths:
        match |= Q(**{f"{path}__icontains": text})
    return queryset.filter(match)


def _filter_entered_rows(queryset, model, filters):
    names = {field.name for field in model._meta.fields}
    if filters["region"]:
        queryset = queryset.filter(region_id=filters["region"])
    if filters["year"]:
        queryset = queryset.filter(year=filters["year"])
    if filters["crop"]:
        queryset = queryset.filter(crop_id=filters["crop"]) if "crop" in names else queryset.none()
    if filters["point"]:
        queryset = queryset.filter(latitude=filters["point"][0], longitude=filters["point"][1])
    if filters["q"]:
        related = {"region": "region__name", "year": "year__label", "crop": "crop__name",
                   "irrigation_method": "irrigation_method__name", "created_by": "created_by__username"}
        paths = [related.get(field.name, field.name) for field in model._meta.fields
                 if field.name in related or not field.is_relation]
        queryset = _browser_search(queryset, paths, filters["q"])
    return queryset


def _filter_view_only_rows(queryset, config, filters):
    from ..services import basin_climate

    if filters["crop"] or filters["point"]:      # these tables have neither
        return queryset.none()
    if filters["region"]:
        if config.get("basin_only"):
            region = Region.objects.filter(pk=filters["region"]).first()
            if region is None or not basin_climate.covers(region):
                return queryset.none()
        else:
            queryset = queryset.filter(**{config["region_path"]: filters["region"]})
    if filters["year"]:
        # Labels are a year ("2024") or a span ("2020 - 2024").
        years = re.findall(r"\d{4}", filters["year"].label)
        if not years:
            return queryset.none()
        queryset = queryset.filter(**{f"{config['date_field']}__year__gte": int(years[0]),
                                      f"{config['date_field']}__year__lte": int(years[-1])})
    if filters["q"]:
        queryset = _browser_search(queryset, [path for _header, path, _decimals in config["columns"]], filters["q"])
    return queryset


def _view_only_row(obj, columns):
    values = []
    for _header, path, decimals in columns:
        value = obj
        for part in path.split("__"):
            value = getattr(value, part, None)
        if isinstance(value, bool):
            value = "Yes" if value else "No"
        elif isinstance(value, datetime.datetime):
            value = timezone.localtime(value).strftime("%Y-%m-%d %H:%M")
        elif decimals is not None and value is not None:
            value = f"{value:.{decimals}f}"
        values.append(_metric_browser_value(value))
    return {"pk": obj.pk, "values": values}


def _build_browser_section(key, config, params, filters):
    """One table of the metrics page: its total, and the page of matching rows
    asked for by page_<key>."""
    view_only = key in VIEW_ONLY_BROWSER_CONFIGS
    model = config["model"]
    queryset = model.objects.select_related(*config.get("select_related", ()))
    if view_only:
        queryset = _filter_view_only_rows(queryset, config, filters).order_by(*config["order_by"])
    else:
        queryset = _filter_entered_rows(queryset, model, filters).order_by("-id")
    paginator = Paginator(queryset, BROWSER_PAGE_SIZE)
    page = paginator.get_page(params.get(f"page_{key}"))

    def link(number):
        query = {name: value for name, value in params.items() if value}
        query[f"page_{key}"] = number
        return f"?{urlencode(query)}#{key}"

    section = {
        "key": key,
        "title": config["title"],
        "model_name": model.__name__,
        "view_only": view_only,
        "count": model.objects.count(),
        "matches": paginator.count,
        "page": page,
        "pages": [(n, link(n) if isinstance(n, int) else "")
                  for n in paginator.get_elided_page_range(page.number, on_each_side=2, on_ends=1)],
        "previous_url": link(page.number - 1) if page.has_previous() else "",
        "next_url": link(page.number + 1) if page.has_next() else "",
    }
    if view_only:
        section["headers"] = [header for header, _path, _decimals in config["columns"]]
        section["rows"] = [_view_only_row(obj, config["columns"]) for obj in page]
    else:
        section["headers"] = [field.verbose_name.title() for field in model._meta.fields]
        section["rows"] = [_build_browser_row(obj) for obj in page]
        section["add_url"] = reverse(config["add_url"])
        section["export_url"] = reverse("dashboard:export_metrics", args=[config["export_type"]])
    return section


def _browser_points(region_id=None):
    """Distinct "lat,lon" of the entered rows, for the Point filter."""
    points = set()
    for config in METRIC_BROWSER_CONFIGS.values():
        rows = config["model"].objects.exclude(latitude=None).exclude(longitude=None)
        if region_id:
            rows = rows.filter(region_id=region_id)
        points.update(rows.order_by().values_list("latitude", "longitude").distinct())
    return [f"{lat:.6f},{lon:.6f}" for lat, lon in sorted(points)]


# ============== RISK CALCULATION ==============
# Drought severity is read from the MEASURED SPEI-3 (DroughtIndices). Crop and
# irrigation method only rescale that severity - they never invent it. With no
# recent reading the result is explicitly "Unknown": a missing or stale reading
# must never be reported as low risk.
#
# Readings refresh monthly, so up to ~2 months old is normal. Anything older
# than this and the region is effectively unassessed, not fine.
SPEI_STALE_AFTER_DAYS = 75

# How exposed a crop is to the same regional drought, as a multiplier on the
# SPEI-derived score. Coarse agronomic heuristics, not measurements: the point
# is only that one regional drought is not equally damaging for every crop.
# Deep-rooted perennials buffer a dry spell far better than shallow-rooted
# crops at their most sensitive growth stage.
_CROP_SENSITIVITY = (
    (("blé", "ble", "durum", "wheat"), 1.25),
    (("maïs", "mais", "corn", "riz", "rice"), 1.20),
    (("pomme de terre", "potato", "tomate", "tomato"), 1.20),
    (("orge", "barley", "avocat", "avocado"), 1.00),
    (("olive", "oliv", "palmier", "date", "amande", "almond", "figuier"), 0.80),
)

# How well the irrigation method buffers the crop, as a score adjustment.
# Typical field application efficiency: drip ~90-95%, sprinkler/pivot ~65-85%,
# gravity/flooded ~45-60%. A poorly buffered crop suffers more from one SPEI.
_IRRIGATION_BUFFER = (
    (("goutte", "drip"), -5),
    (("gravitaire", "flood", "submersion", "ruissellement"), 5),
)


def _crop_sensitivity(crop_name):
    lowered = (crop_name or "").lower()
    for tokens, factor in _CROP_SENSITIVITY:
        if any(token in lowered for token in tokens):
            return factor
    return 1.0


def _irrigation_buffer(irrigation_name):
    lowered = (irrigation_name or "").lower()
    for tokens, delta in _IRRIGATION_BUFFER:
        if any(token in lowered for token in tokens):
            return delta
    return 0


def assess_drought_risk(region, crop_name, irrigation_name, as_of=None):
    """Drought exposure for a crop in a region under a given irrigation method.

    Severity comes from the newest measured SPEI-3 for the region; crop and
    irrigation only rescale it. Returns a dict so callers can surface the SPEI,
    the score, the reading date, and whether that reading is still current.
    """
    from ..services.assistant_brain import _level_from_score, _score_from_spei

    as_of = as_of or timezone.now().date()
    result = {
        "spei": None,
        "score": None,
        "level": None,
        # Presentation band: low | moderate | high | unknown. Templates must use
        # this rather than substring-matching the level name, so that "Extreme"
        # can never fall through to a reassuring colour.
        "band": "unknown",
        "measured_on": None,
        "days_old": None,
        "stale": True,
        "assessed": False,
        "crop_sensitivity": _crop_sensitivity(crop_name),
        "irrigation_buffer": _irrigation_buffer(irrigation_name),
        # Which SPEI-3 record the assessment rests on: merged | mean | single.
        "source": None,
        "source_label": "",
        "n_readings": 0,
        "risk_level": _("Unknown"),
        "recommendation": "",
    }

    if region is None:
        result["recommendation"] = _(
            "No region was selected, so no drought assessment can be made."
        )
        return result

    # A region can hold several SPEI-3 rows for the same month: one per weather
    # station plus a "merged" regional series. Taking "the newest row" would pick
    # one of them at random, so the rule is explicit: newest month, then the
    # merged series if it exists, otherwise the mean of that month's rows.
    readings = DroughtIndices.objects.filter(region=region).exclude(spei_3month=None)
    reading = readings.order_by("-measurement_date", "-id").first()
    same_month = []
    if reading is not None:
        same_month = list(readings.filter(measurement_date=reading.measurement_date).order_by("id"))
        merged = [row for row in same_month if (row.subregion or "") == "merged"]
        if merged:
            reading = merged[-1]
            result["source"] = "merged"
        elif len(same_month) > 1:
            result["source"] = "mean"
        else:
            result["source"] = "single"
        result["n_readings"] = len(same_month)
    if reading is None:
        result["recommendation"] = _(
            "No SPEI-3 reading exists for this region, so the drought risk cannot be "
            "determined. Run the drought-index import before assessing risk."
        )
        return result

    if result["source"] == "mean":
        spei = sum(float(row.spei_3month) for row in same_month) / len(same_month)
    else:
        spei = float(reading.spei_3month)
    result["source_label"] = {
        "merged": _("Weather stations, merged regional series"),
        "mean": _("Weather stations, mean of %(n)s readings") % {"n": len(same_month)},
        "single": _("Regional drought-index record"),
    }[result["source"]]
    # measurement_date is declared a DateField but the column is a timestamp,
    # so the value can come back as a datetime. Normalise before arithmetic.
    measured_on = reading.measurement_date
    if isinstance(measured_on, datetime.datetime):
        measured_on = (timezone.localtime(measured_on) if timezone.is_aware(measured_on)
                       else measured_on).date()
    days_old = (as_of - measured_on).days

    score = _score_from_spei(spei) or 0
    score = score * result["crop_sensitivity"] + result["irrigation_buffer"]
    score = int(round(max(0, min(100, score))))
    level = _level_from_score(score)

    result.update({
        "spei": round(spei, 2),
        "score": score,
        "level": level,
        "measured_on": measured_on,
        "days_old": days_old,
        "stale": days_old > SPEI_STALE_AFTER_DAYS,
    })

    if result["stale"]:
        months = max(1, round(days_old / 30.44))
        result["risk_level"] = _("Unknown (stale data)")
        result["recommendation"] = _(
            "No current assessment is possible: the newest SPEI-3 reading for this "
            "region is %(months)s months old (%(date)s). Re-run the drought-index "
            "import before acting on this result. For reference only, that reading was "
            "%(level)s (SPEI-3 %(spei)s)."
        ) % {"months": months, "date": measured_on.strftime("%Y-%m"),
             "level": level, "spei": spei}
        return result

    advice = {
        "Normal": _(
            "SPEI-3 is %(spei)s as of %(date)s: no drought stress indicated. Keep the "
            "current irrigation schedule and monitor weekly."
        ),
        "Mild": _(
            "Near-normal: SPEI-3 is %(spei)s as of %(date)s. Keep normal monitoring and "
            "avoid unnecessary irrigation."
        ),
        "Moderate": _(
            "Moderate drought: SPEI-3 is %(spei)s as of %(date)s. Shorten the irrigation "
            "interval slightly and prioritise the most sensitive growth stage."
        ),
        "Severe": _(
            "Severe drought: SPEI-3 is %(spei)s as of %(date)s. Increase irrigation "
            "frequency, concentrate limited water on the most sensitive growth stage, and "
            "postpone any non-essential sowing."
        ),
        "Extreme": _(
            "Extreme drought: SPEI-3 is %(spei)s as of %(date)s. Water availability is "
            "the binding constraint. Prioritise the most sensitive crop areas, and "
            "consider deferring water-demanding crops until conditions improve."
        ),
    }.get(level, _(
        "SPEI-3 is %(spei)s (%(level)s) as of %(date)s."
    ))

    note = ""
    if result["irrigation_buffer"] > 0 and level in ("Moderate", "Severe", "Extreme"):
        note = " " + _(
            "Note: gravity-fed irrigation loses a large share of applied water, so "
            "the crop is less buffered than the regional index alone suggests."
        )
    elif result["irrigation_buffer"] < 0 and level in ("Severe", "Extreme"):
        note = " " + _(
            "Note: drip irrigation delivers water efficiently, which partially "
            "buffers this deficit."
        )

    result["risk_level"] = level
    result["band"] = {"Normal": "low", "Mild": "low",
                      "Moderate": "moderate"}.get(level, "high")
    result["recommendation"] = (advice + note) % {
        "spei": spei, "level": level, "date": measured_on.strftime("%Y-%m"),
    }
    result["assessed"] = True
    return result


def _calculate_risk(crop_name, irrigation_name, region=None):
    """Backwards-compatible (risk_level, recommendation) pair."""
    outcome = assess_drought_risk(region, crop_name, irrigation_name)
    return outcome["risk_level"], outcome["recommendation"]


def _degree_to_compass(degree):
    directions = ["N", "NE", "E", "SE", "S", "SO", "O", "NO"]
    idx = int((degree % 360) / 45 + 0.5) % 8
    return directions[idx]


# ============== MAP & DASHBOARD CONFIG ==============

def _region_map_config():
    return {
        "tunisia": {
            "center": [37.13, 9.67],
            "zoom": 8,
            "label": _("Ichkeul National Park, Tunisia"),
        },
        "morocco": {
            "center": [34.02, -6.84],
            "zoom": 8,
            "label": _("Rabat area, Morocco"),
        },
        "algeria": {
            "center": [36.75, 3.06],
            "zoom": 8,
            "label": _("Algiers area, Algeria"),
        },
    }


def _lakes_by_region():
    return {
        "tunisia": [
            {"key": "ichkeul", "label": _("Lake Ichkeul"), "center": [37.16, 9.66], "zoom": 11},
            {"key": "ghezala", "label": _("Lake Ghezala"), "center": [37.03, 9.34], "zoom": 11},
            {"key": "bizerte", "label": _("Lake of Bizerte"), "center": [37.23, 9.89], "zoom": 11},
        ],
        "morocco": [
            {"key": "dayet-aoua", "label": _("Dayet Aoua"), "center": [33.53, -5.02], "zoom": 11},
            {"key": "afennourir", "label": _("Lake Afennourir"), "center": [33.28, -5.35], "zoom": 11},
            {"key": "bin-el-ouidane", "label": _("Bin el Ouidane"), "center": [32.11, -6.45], "zoom": 11},
        ],
        "algeria": [
            {"key": "oubeira", "label": _("Lake Oubeira"), "center": [36.86, 8.44], "zoom": 11},
            {"key": "fetzara", "label": _("Lake Fetzara"), "center": [36.82, 7.53], "zoom": 11},
            {"key": "melah", "label": _("Lake Mellah"), "center": [36.90, 8.33], "zoom": 11},
        ],
    }


def _navbar_lakes():
    """The navbar offers one country (Tunisia) and one location (Lake Ichkeul)."""
    return {"tunisia": [lake for lake in _lakes_by_region()["tunisia"] if lake["key"] == "ichkeul"]}


def _dashboard_js_i18n():
    return {
        "map_centered_on": _("Map centered on __PLACE__."),
        "map_unavailable": _("The map could not be loaded. Please reload the page."),
        "drawings_cleared": _("All drawings have been removed."),
        "select_mode": _("Selection mode: click a drawn area to see its details."),
        "draw_mode": _("Draw mode: trace a polygon to measure the area."),
        "measure_mode": _("Ruler mode: click two points on the map to measure distance."),
        "ping_mode": _("Ping mode: click a point for exact live metrics."),
        "ruler_cleared": _("Ruler measurement cleared."),
        "ping_no_live": _("Ping saved, but live metrics are unavailable for now."),
        "first_point_done": _("First point recorded. Click the second point."),
        "distance_line": _("Distance: __M__ m (__KM__ km)."),
        "polygon_center": _("Center: __LAT__, __LNG__"),
        "polygon_line": _(
            "Area: __M2__ m\u00b2 (__HA__ ha, __KM2__ km\u00b2) | Perimeter: __PM__ m | Center: __LAT__, __LNG__"
        ),
        "ping_line": _(
            "Ping: __LAT__, __LNG__ | Wind: __WS__ km/h | Temp: __T__\u00b0C | Humidity: __H__% | Rain: __R__ mm"
        ),
        "sensor_drop_mode": _("Sensor drop mode: click the map to place a sensor pin."),
        "sensor_coords_filled": _("Coordinates filled. Complete the form and submit."),
    }


# ============== CHART / SVG HELPERS ==============

def _svg_points(values, vmin=None, vmax=None, svg_x_start=25, svg_x_end=295, svg_y_top=10, svg_y_bottom=130):
    n = len(values)
    if n == 0:
        return ""
    if n == 1:
        x = (svg_x_start + svg_x_end) / 2
        return f"{x:.1f},{((svg_y_top + svg_y_bottom) / 2):.1f}"
    lo = vmin if vmin is not None else min(values)
    hi = vmax if vmax is not None else max(values)
    if hi == lo:
        hi = lo + 1
    pts = []
    for i, v in enumerate(values):
        x = svg_x_start + (i / (n - 1)) * (svg_x_end - svg_x_start)
        norm = (v - lo) / (hi - lo)
        y = svg_y_bottom - norm * (svg_y_bottom - svg_y_top)
        pts.append(f"{x:.1f},{y:.1f}")
    return " ".join(pts)


def _month_labels(queryset=None, limit=12):
    if queryset is None:
        return ["Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
                "Jan", "Feb", "Mar", "Apr", "May"]
    ms = []
    seen = set()
    for obj in queryset:
        if obj.measurement_date:
            m = obj.measurement_date.strftime("%b")
            if m not in seen:
                ms.append(m)
                seen.add(m)
            if len(ms) >= limit:
                break
    ms.reverse()
    while len(ms) < limit:
        ms.insert(0, "")
    return ms[:limit]


def _chart_series(queryset, field, limit=12):
    vals = []
    for obj in queryset:
        v = getattr(obj, field)
        if v is not None:
            vals.append(float(v))
        if len(vals) >= limit:
            break
    vals.reverse()  # newest-first -> chronological order
    return vals


def _chart_months(queryset, field, limit=12):
    """Return exactly `limit` month labels aligned 1:1 with _chart_series()."""
    labels = []
    for obj in queryset:
        v = getattr(obj, field, None)
        if v is not None:
            labels.append(obj.measurement_date.strftime("%b") if obj.measurement_date else "")
        if len(labels) >= limit:
            break
    labels.reverse()
    while len(labels) < limit:
        labels.insert(0, "")
    return labels[:limit]


def _normalize(values):
    """Scale values to 0-100% based on data min/max."""
    if not values:
        return values
    lo, hi = min(values), max(values)
    if hi == lo:
        return [50.0] * len(values)
    return [(v - lo) / (hi - lo) * 100 for v in values]


def _year_series(queryset, field, n=12):
    """Extract n evenly-spaced values from a queryset (newest-first) for yearly view."""
    all_vals = []
    for obj in queryset:
        v = getattr(obj, field)
        if v is not None:
            all_vals.append(float(v))
    if not all_vals:
        return []
    all_vals.reverse()  # chronological
    if len(all_vals) <= n:
        return all_vals
    step = (len(all_vals) - 1) / n
    return [all_vals[round(i * step)] for i in range(n)]


def _year_months(queryset, field, n=12):
    """Month labels aligned with _year_series()."""
    all_dates = []
    for obj in queryset:
        v = getattr(obj, field, None)
        if v is not None:
            all_dates.append(obj.measurement_date)
    if not all_dates:
        return [""] * n
    all_dates.reverse()
    if len(all_dates) <= n:
        labels = [d.strftime("%b") if d else "" for d in all_dates]
        while len(labels) < n:
            labels.insert(0, "")
        return labels[:n]
    step = (len(all_dates) - 1) / n
    labels = []
    for i in range(n):
        d = all_dates[round(i * step)]
        labels.append(d.strftime("%b") if d else "")
    return labels


def _get_region_stations(region, year=None):
    """Return station coordinates and their latest metrics for the given region.

    Extracts the station coordinates from region.sample_points (such as the two
    ground stations 'v8 st humide inf' and 'v8 st sub humide') and pairs each with its
    latest database measurements (ClimateMetrics, DroughtIndices) to drive heatmap origins.
    """
    stations = []
    if not region:
        return stations

    sample_points = region.sample_points or []
    if not sample_points and region.latitude and region.longitude:
        sample_points = [{'lat': float(region.latitude), 'lon': float(region.longitude), 'name': region.name}]

    year_num = None
    if year:
        try:
            year_num = int(str(year.label if hasattr(year, 'label') else year).split()[0])
        except (ValueError, AttributeError):
            year_num = None

    # A station inside the Ichkeul grid takes the risk of its grid cell, so the
    # markers show the same forecast as the risk cards and the Forecast map.
    from ..models import DroughtGridForecast
    from ..services import grid_risk
    grid_run = DroughtGridForecast.objects.first()
    grid_view = grid_risk.headline_view(grid_run.payload) if grid_run else None

    for idx, sp in enumerate(sample_points, start=1):
        try:
            s_lat = float(sp['lat'])
            s_lon = float(sp['lon'])
        except (KeyError, ValueError, TypeError):
            continue

        raw_name = sp.get('name', f'Station {idx}')
        if 'humide inf' in raw_name.lower():
            label = 'Station Humide Inférieure'
        elif 'sub humide' in raw_name.lower():
            label = 'Station Sub-Humide'
        else:
            label = raw_name

        cm_query = ClimateMetrics.objects.filter(latitude=s_lat, longitude=s_lon)
        di_query = DroughtIndices.objects.filter(latitude=s_lat, longitude=s_lon)
        if year_num:
            cm_year = cm_query.filter(measurement_date__year=year_num).order_by('-measurement_date').first()
            di_year = di_query.filter(measurement_date__year=year_num).order_by('-measurement_date').first()
            cm = cm_year or cm_query.order_by('-measurement_date').first()
            di = di_year or di_query.order_by('-measurement_date').first()
        else:
            cm = cm_query.order_by('-measurement_date').first()
            di = di_query.order_by('-measurement_date').first()

        spei_val = float(di.spei_3month) if di and di.spei_3month is not None else None
        spi_val = float(di.spi_3month) if di and di.spi_3month is not None else None
        # Same SPEI/SPI -> 0-100 scale as every other risk figure (Normal <= 20 ... Extreme > 80).
        from ..services.assistant_brain import _score_from_spei
        index_val = spei_val if spei_val is not None else spi_val
        st_risk = _score_from_spei(index_val) if index_val is not None else None
        cell = grid_risk.cell_headline(grid_run.payload, s_lat, s_lon, *grid_view) if grid_run else None
        st_level = None
        if cell and cell['score'] is not None:
            st_risk, st_level = cell['score'], cell['level']

        temp_c = float(cm.temperature_mean_c) if cm and cm.temperature_mean_c is not None else None
        rain_mm = float(cm.rainfall_mm) if cm and cm.rainfall_mm is not None else None
        humidity = int(cm.relative_humidity_percent) if cm and cm.relative_humidity_percent is not None else None
        wind_ms = float(cm.wind_speed_ms) if cm and cm.wind_speed_ms is not None else None
        severity = str(di.drought_severity_class) if di and di.drought_severity_class else 'Unknown'
        date_str = cm.measurement_date.strftime('%Y-%m-%d') if cm and cm.measurement_date else None

        stations.append({
            'id': idx,
            'name': raw_name,
            'label': label,
            'lat': s_lat,
            'lon': s_lon,
            'temp_c': temp_c,
            'rain_mm': rain_mm,
            'humidity': humidity,
            'wind_speed_ms': wind_ms,
            'spei': spei_val,
            'spi': spi_val,
            'severity': severity,
            'risk_score': st_risk,
            'risk_level': st_level,
            'risk_spei': cell['spei'] if cell else None,
            'risk_source': ('grid_cell' if cell and cell['score'] is not None
                            else 'station_spei' if st_risk is not None else None),
            'grid_cell': cell['cell'] if cell else None,
            'date': date_str,
        })

    return stations