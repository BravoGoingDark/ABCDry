from django.conf import settings
from django.contrib.auth.models import User
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver


class Region(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='region_id')
    name = models.CharField(max_length=100, unique=True)
    country = models.CharField(max_length=100, blank=True, null=True)
    latitude = models.DecimalField(max_digits=10, decimal_places=6, blank=True, null=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=6, blank=True, null=True)
    elevation_m = models.IntegerField(blank=True, null=True)
    area_km2 = models.DecimalField(max_digits=12, decimal_places=2, blank=True, null=True)
    description = models.TextField(blank=True, null=True)
    radius_km = models.DecimalField(max_digits=8, decimal_places=2, default=100.0)
    sample_points = models.JSONField(
        blank=True, null=True,
        help_text='List of [lat, lon] land points for multi-point satellite sampling. '
                  'NDVI and LST are sampled at each point and median is stored.',
    )

    class Meta:
        db_table = 'regions'

    def __str__(self):
        return self.name

    @property
    def sample_geometries(self):
        """Return ee.Geometry.Point list for each sample point, or [center point]."""
        if self.sample_points:
            return self.sample_points
        return [[float(self.latitude), float(self.longitude)]]


class ObservationYear(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='year_id')
    label = models.CharField(max_length=30, unique=True)

    class Meta:
        db_table = 'observation_years'

    def __str__(self):
        return self.label


class CropType(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='crop_id')
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        db_table = 'crop_types'

    def __str__(self):
        return self.name


class IrrigationMethod(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='irrigation_id')
    name = models.CharField(max_length=100, unique=True)

    class Meta:
        db_table = 'irrigation_methods'

    def __str__(self):
        return self.name


class EnvironmentalSnapshot(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='snapshot_id')
    region = models.ForeignKey(Region, on_delete=models.CASCADE)
    year = models.ForeignKey(ObservationYear, on_delete=models.CASCADE)
    time = models.DateTimeField(db_column='time', auto_now_add=True)
    wind_speed_kmh = models.DecimalField(max_digits=5, decimal_places=1, default=0)
    wind_gust_kmh = models.DecimalField(max_digits=5, decimal_places=1, default=0)
    wind_direction = models.CharField(max_length=10, default="NE")
    rainfall_mm = models.DecimalField(max_digits=6, decimal_places=1, default=0)
    rainfall_delta_percent = models.IntegerField(default=0)
    ph_level = models.DecimalField(max_digits=3, decimal_places=1, default=7.0)
    npk_index = models.CharField(max_length=20, default="Med-High")
    temperature_c = models.DecimalField(max_digits=4, decimal_places=1, default=25)
    humidity_percent = models.IntegerField(default=60)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='environmental_snapshots')
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'environmental_snapshots'
        unique_together = ("region", "year")

    def __str__(self):
        return f"{self.region} - {self.year}"


class RiskAssessment(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='assessment_id')
    region = models.ForeignKey(Region, on_delete=models.CASCADE)
    year = models.ForeignKey(ObservationYear, on_delete=models.CASCADE)
    crop = models.ForeignKey(CropType, on_delete=models.CASCADE)
    irrigation = models.ForeignKey(IrrigationMethod, on_delete=models.CASCADE)
    risk_level = models.CharField(max_length=30)
    recommendation = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='risk_assessments')

    class Meta:
        db_table = 'risk_assessments'
        indexes = [
            models.Index(fields=['-created_at']),
        ]

    def __str__(self):
        return f"{self.crop} - {self.risk_level}"


# ============== SOIL METRICS ==============
class SoilMetrics(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='metric_id')
    region = models.ForeignKey(Region, on_delete=models.CASCADE, related_name='soil_metrics')
    year = models.ForeignKey(ObservationYear, on_delete=models.CASCADE)
    measurement_date = models.DateField(db_column='time')
    latitude = models.DecimalField(max_digits=10, decimal_places=6, blank=True, null=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=6, blank=True, null=True)
    SUBREGION_CHOICES = [
        ('v8_st_humide_inf', 'V8 St Humide Inf'),
        ('v8_st_sub_humide', 'V8 St Sub Humide'),
    ]
    subregion = models.CharField(max_length=20, choices=SUBREGION_CHOICES, blank=True, null=True, help_text='Sampling point station within the region')
    
    # Moisture Content
    moisture_content_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="Volumetric water content (%)")
    
    # Texture & Structure
    sand_ratio = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="Sand ratio (%)")
    clay_ratio = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="Clay ratio (%)")
    silt_ratio = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="Silt ratio (%)")
    
    # Depth & Root Zone
    root_zone_depth_mm = models.IntegerField(null=True, blank=True, help_text="Available water holding capacity (mm)")
    
    # Organic Matter
    organic_matter_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="Organic matter content (%)")
    
    # Infiltration
    infiltration_rate_mmhr = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, help_text="Infiltration rate (mm/hr)")
    
    # Soil Water Thresholds
    field_capacity_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="Field capacity threshold (%)")
    wilting_point_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="Wilting point threshold (%)")
    
    # Salinity & pH
    salinity_ece_dsm = models.DecimalField(max_digits=5, decimal_places=3, null=True, blank=True, help_text="Electrical conductivity (dS/m)")
    ph_level = models.DecimalField(max_digits=3, decimal_places=1, null=True, blank=True, help_text="Soil pH level")
    
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='soil_metric_entries')
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'soil_metrics'
        constraints = [
            models.UniqueConstraint(fields=('region', 'year', 'measurement_date', 'latitude', 'longitude'), name='uniq_soil_region_year_date_point'),
        ]
        ordering = ['-measurement_date']
    
    def __str__(self):
        return f"Soil - {self.region} - {self.measurement_date}"


# ============== CLIMATE & WEATHER METRICS ==============
class ClimateMetrics(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='metric_id')
    region = models.ForeignKey(Region, on_delete=models.CASCADE, related_name='climate_metrics')
    year = models.ForeignKey(ObservationYear, on_delete=models.CASCADE)
    measurement_date = models.DateField(db_column='time')
    latitude = models.DecimalField(max_digits=10, decimal_places=6, blank=True, null=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=6, blank=True, null=True)
    SUBREGION_CHOICES = [
        ('v8_st_humide_inf', 'V8 St Humide Inf'),
        ('v8_st_sub_humide', 'V8 St Sub Humide'),
    ]
    subregion = models.CharField(max_length=20, choices=SUBREGION_CHOICES, blank=True, null=True, help_text='Sampling point station within the region')
    
    # Rainfall
    rainfall_mm = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True, help_text="Rainfall amount (mm)")
    rainfall_source = models.CharField(max_length=10, null=True, blank=True, help_text="Rainfall source: CHIRPS or IMERG")
    seasonal_rainfall_variability = models.CharField(max_length=50, blank=True, help_text="Seasonal variability classification")
    
    # Temperature
    temperature_max_c = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True, help_text="Daily max temperature (°C)")
    temperature_min_c = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True, help_text="Daily min temperature (°C)")
    temperature_mean_c = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True, help_text="Daily mean temperature (°C)")
    
    # Humidity
    relative_humidity_percent = models.IntegerField(null=True, blank=True, help_text="Relative humidity (%)")
    
    # Wind
    wind_speed_ms = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True, help_text="Wind speed (m/s at 2m height)")
    
    # Solar Radiation
    solar_radiation_mjm2day = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, help_text="Solar radiation (MJ/m²/day)")
    
    # Evapotranspiration
    evapotranspiration_et0_mmday = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="Reference ET₀ (mm/day)")
    evapotranspiration_etc_mmday = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="Crop ET (mm/day)")
    
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='climate_metric_entries')
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'climate_metrics'
        constraints = [
            models.UniqueConstraint(fields=('region', 'year', 'measurement_date', 'latitude', 'longitude'), name='uniq_climate_region_year_date_point'),
        ]
        ordering = ['-measurement_date']
        indexes = [
            models.Index(fields=['region', 'measurement_date']),
        ]
    
    def __str__(self):
        return f"Climate - {self.region} - {self.measurement_date}"


# ============== DROUGHT INDICES ==============
class DroughtIndices(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='metric_id')
    region = models.ForeignKey(Region, on_delete=models.CASCADE, related_name='drought_indices')
    year = models.ForeignKey(ObservationYear, on_delete=models.CASCADE)
    measurement_date = models.DateField(db_column='time')
    latitude = models.DecimalField(max_digits=10, decimal_places=6, blank=True, null=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=6, blank=True, null=True)
    SUBREGION_CHOICES = [
        ('v8_st_humide_inf', 'V8 St Humide Inf'),
        ('v8_st_sub_humide', 'V8 St Sub Humide'),
    ]
    subregion = models.CharField(max_length=20, choices=SUBREGION_CHOICES, blank=True, null=True, help_text='Sampling point station within the region')
    
    # SPI - Standardized Precipitation Index
    spi_1month = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="SPI 1-month")
    spi_3month = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="SPI 3-month")
    spi_12month = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="SPI 12-month")
    
    # SPEI - Standardized Precipitation-Evapotranspiration Index
    spei_1month = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="SPEI 1-month")
    spei_3month = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="SPEI 3-month")
    spei_12month = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="SPEI 12-month")
    
    # PDSI - Palmer Drought Severity Index
    pdsi_value = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="PDSI value")
    
    drought_severity_class = models.CharField(
        max_length=20,
        choices=[
            ('None', 'No Drought'),
            ('Abnormally Dry', 'Abnormally Dry'),
            ('Moderate Drought', 'Moderate Drought'),
            ('Severe Drought', 'Severe Drought'),
            ('Extreme Drought', 'Extreme Drought'),
        ],
        default='None'
    )
    
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='drought_metric_entries')
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'drought_indices'
        constraints = [
            models.UniqueConstraint(fields=('region', 'year', 'measurement_date', 'latitude', 'longitude'), name='uniq_drought_region_year_date_point'),
        ]
        ordering = ['-measurement_date']
        indexes = [
            models.Index(fields=['region', 'measurement_date']),
        ]
    
    def __str__(self):
        return f"Drought - {self.region} - {self.drought_severity_class}"


# ============== AGRICULTURAL & CROP METRICS ==============
class AgriculturalMetrics(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='metric_id')
    region = models.ForeignKey(Region, on_delete=models.CASCADE, related_name='agricultural_metrics')
    year = models.ForeignKey(ObservationYear, on_delete=models.CASCADE)
    crop = models.ForeignKey(CropType, on_delete=models.CASCADE)
    measurement_date = models.DateField(db_column='time')
    latitude = models.DecimalField(max_digits=10, decimal_places=6, blank=True, null=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=6, blank=True, null=True)
    SUBREGION_CHOICES = [
        ('v8_st_humide_inf', 'V8 St Humide Inf'),
        ('v8_st_sub_humide', 'V8 St Sub Humide'),
    ]
    subregion = models.CharField(max_length=20, choices=SUBREGION_CHOICES, blank=True, null=True, help_text='Sampling point station within the region')
    
    # Crop Stage
    GROWTH_STAGES = [
        ('Germination', 'Germination'),
        ('Vegetative', 'Vegetative'),
        ('Flowering', 'Flowering'),
        ('Grain Filling', 'Grain Filling'),
        ('Maturity', 'Maturity'),
    ]
    growth_stage = models.CharField(max_length=20, choices=GROWTH_STAGES)
    
    # Crop Coefficient
    crop_coefficient_kc = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True, help_text="Crop coefficient (Kc)")
    
    # Crop Water Requirement
    crop_water_requirement_mmday = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="CWR (mm/day)")
    
    # Yield Reduction Factors
    yield_reduction_factor = models.DecimalField(max_digits=5, decimal_places=3, null=True, blank=True, help_text="Sensitivity to water stress (0-1)")
    
    # Irrigation
    irrigation_method = models.ForeignKey(IrrigationMethod, on_delete=models.SET_NULL, null=True, blank=True, db_column='irrigation_id')
    irrigation_efficiency_percent = models.IntegerField(null=True, blank=True, help_text="Irrigation efficiency (%)")
    water_applied_mm = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, help_text="Water applied (mm)")
    
    # Plant Stress
    leaf_temperature_c = models.DecimalField(max_digits=4, decimal_places=1, null=True, blank=True, help_text="Leaf temperature (°C)")
    stomatal_conductance = models.DecimalField(max_digits=6, decimal_places=3, null=True, blank=True, help_text="Stomatal conductance (mol/m²/s)")
    
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='agricultural_metric_entries')
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'agricultural_metrics'
        ordering = ['-measurement_date']
        indexes = [
            models.Index(fields=['region', 'crop', 'measurement_date']),
        ]
    
    def __str__(self):
        return f"{self.crop} - {self.region} - {self.measurement_date}"


# ============== REMOTE SENSING METRICS ==============
class RemoteSensingMetrics(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='metric_id')
    region = models.ForeignKey(Region, on_delete=models.CASCADE, related_name='remote_sensing')
    year = models.ForeignKey(ObservationYear, on_delete=models.CASCADE)
    measurement_date = models.DateField(db_column='time')
    latitude = models.DecimalField(max_digits=10, decimal_places=6, blank=True, null=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=6, blank=True, null=True)
    SUBREGION_CHOICES = [
        ('v8_st_humide_inf', 'V8 St Humide Inf'),
        ('v8_st_sub_humide', 'V8 St Sub Humide'),
    ]
    subregion = models.CharField(max_length=20, choices=SUBREGION_CHOICES, blank=True, null=True, help_text='Sampling point station within the region')
    
    # NDVI - Vegetation Index
    ndvi = models.DecimalField(max_digits=4, decimal_places=3, null=True, blank=True, help_text="NDVI (-1 to 1, vegetation health)")
    
    # NDWI - Water Index
    ndwi = models.DecimalField(max_digits=4, decimal_places=3, null=True, blank=True, help_text="NDWI (water content in vegetation)")
    
    # LST - Land Surface Temperature
    land_surface_temperature_c = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="LST (°C)")
    
    # Satellite Soil Moisture
    satellite_soil_moisture_percent = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="Soil moisture from satellite (%)")
    satellite_source = models.CharField(
        max_length=50,
        blank=True,
        choices=[
            ('SMAP', 'SMAP'),
            ('Sentinel-1', 'Sentinel-1'),
            ('Sentinel-2', 'Sentinel-2'),
            ('Sentinel-3', 'Sentinel-3'),
            ('MODIS', 'MODIS'),
            ('Landsat', 'Landsat'),
        ]
    )
    
    # VCI - Vegetation Condition Index
    vegetation_condition_index = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="VCI (% of normal)")
    
    # ET from SEBAL/METRIC
    evapotranspiration_sebal_mmday = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True, help_text="ET from SEBAL/METRIC (mm/day)")
    
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='remote_sensing_metric_entries')
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'remote_sensing_metrics'
        constraints = [
            models.UniqueConstraint(fields=('region', 'year', 'measurement_date', 'latitude', 'longitude'), name='uniq_remote_region_year_date_point'),
        ]
        ordering = ['-measurement_date']
        indexes = [
            models.Index(fields=['region', 'measurement_date']),
        ]
    
    def __str__(self):
        return f"Remote Sensing - {self.region} - {self.measurement_date}"


# ============== HYDROLOGY & WATER BALANCE ==============
class HydrologyMetrics(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='metric_id')
    region = models.ForeignKey(Region, on_delete=models.CASCADE, related_name='hydrology_metrics')
    year = models.ForeignKey(ObservationYear, on_delete=models.CASCADE)
    measurement_date = models.DateField(db_column='time')
    latitude = models.DecimalField(max_digits=10, decimal_places=6, blank=True, null=True)
    longitude = models.DecimalField(max_digits=10, decimal_places=6, blank=True, null=True)
    SUBREGION_CHOICES = [
        ('v8_st_humide_inf', 'V8 St Humide Inf'),
        ('v8_st_sub_humide', 'V8 St Sub Humide'),
    ]
    subregion = models.CharField(max_length=20, choices=SUBREGION_CHOICES, blank=True, null=True, help_text='Sampling point station within the region')
    
    # Precipitation vs Evapotranspiration
    precipitation_mm = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True, help_text="Precipitation (mm)")
    evapotranspiration_mm = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True, help_text="Evapotranspiration (mm)")
    
    # Groundwater
    groundwater_depth_m = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, help_text="Groundwater depth (m)")
    
    # Runoff & River Flow
    runoff_mm = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True, help_text="Runoff (mm)")
    river_flow_m3s = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True, help_text="River flow (m³/s)")
    
    # Reservoir & Irrigation Supply
    reservoir_storage_m3 = models.DecimalField(max_digits=15, decimal_places=0, null=True, blank=True, help_text="Reservoir storage (m³)")
    irrigation_supply_available_m3 = models.DecimalField(max_digits=15, decimal_places=0, null=True, blank=True, help_text="Available irrigation supply (m³)")
    
    # Soil Water Deficit
    soil_water_deficit_index_mm = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, help_text="Soil water deficit (ETc - available water)")

    water_balance_percent = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True, help_text="Water balance (supply - demand %)")
    
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name='hydrology_metric_entries')
    updated_at = models.DateTimeField(auto_now=True)
    
    class Meta:
        db_table = 'hydrology_metrics'
        constraints = [
            models.UniqueConstraint(fields=('region', 'year', 'measurement_date', 'latitude', 'longitude'), name='uniq_hydro_region_year_date_point'),
        ]
        ordering = ['-measurement_date']
        indexes = [
            models.Index(fields=['region', 'measurement_date']),
        ]
    
    def __str__(self):
        return f"Hydrology - {self.region} - {self.measurement_date}"


# ============== BULK DATA IMPORT ==============
class DataImportLog(models.Model):
    id = models.BigAutoField(primary_key=True, db_column='log_id')
    IMPORT_SOURCES = [
        ('Excel', 'Excel File'),
        ('API', 'API Integration'),
        ('Manual', 'Manual Entry'),
    ]
    
    source = models.CharField(max_length=20, choices=IMPORT_SOURCES)
    filename = models.CharField(max_length=255, blank=True)
    metric_type = models.CharField(max_length=50, help_text="Type of metric imported (Soil, Climate, etc.)")
    records_imported = models.IntegerField(default=0)
    import_date = models.DateTimeField(auto_now_add=True)
    imported_by = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)
    status = models.CharField(
        max_length=20,
        choices=[('Success', 'Success'), ('Failed', 'Failed'), ('Partial', 'Partial')],
        default='Success'
    )
    error_details = models.TextField(blank=True, null=True, help_text="JSON details of import errors")
    
    class Meta:
        db_table = 'data_import_logs'
        ordering = ['-import_date']
        indexes = [
            models.Index(fields=['-import_date']),
        ]
    
    def __str__(self):
        return f"{self.metric_type} - {self.source} - {self.import_date}"



# ============== USER PROFILE & RBAC ==============

class UserProfile(models.Model):
    ROLE_CHOICES = [
        ('superadmin', 'Superadmin'),
        ('subadmin', 'Subadmin'),
        ('viewer', 'Viewer'),
        ('farmer', 'Farmer'),
    ]

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default='viewer')
    region = models.ForeignKey(
        Region, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='assigned_users'
    )
    phone = models.CharField(max_length=30, blank=True, default='',
                             help_text="Farmer's contact number (public signup).")

    class Meta:
        pass

    def __str__(self):
        return f"{self.user.username} ({self.get_role_display()})"

    def is_superadmin(self):
        return self.role == 'superadmin'

    def is_subadmin(self):
        return self.role == 'subadmin'

    def is_viewer(self):
        return self.role == 'viewer'

    def is_farmer(self):
        return self.role == 'farmer'


@receiver(post_save, sender=User)
def ensure_user_profile(sender, instance, **kwargs):
    # Django superusers (createsuperuser, /admin/) get the superadmin role so
    # the app's RBAC agrees with Django's own notion of an administrator.
    role = 'superadmin' if instance.is_superuser else 'viewer'
    profile, created = UserProfile.objects.get_or_create(user=instance, defaults={'role': role})
    if not created and instance.is_superuser and profile.role != 'superadmin':
        profile.role = 'superadmin'
        profile.save(update_fields=['role'])


class Farm(models.Model):
    """A farmer's parcel, drawn on the map as a GeoJSON polygon.

    Stored as plain GeoJSON (not a PostGIS geometry) so it works on every
    supported database backend. Area and centroid are derived on save by
    dashboard.services.farmer_service.
    """
    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name='farms')
    name = models.CharField(max_length=100)
    boundary = models.JSONField(help_text='GeoJSON Polygon geometry (WGS84 lon/lat)')
    area_ha = models.DecimalField(max_digits=10, decimal_places=2)
    centroid_lat = models.DecimalField(max_digits=10, decimal_places=6)
    centroid_lon = models.DecimalField(max_digits=10, decimal_places=6)
    # Nearest region with climate history: drives climatology, the SPEI
    # outlook and the assistant's regional facts.
    region = models.ForeignKey(Region, on_delete=models.SET_NULL, null=True, blank=True,
                               related_name='farms')
    crop = models.CharField(max_length=30, blank=True, default='',
                            help_text='Current crop key (see services.crop_suitability.CROPS)')
    sowing_date = models.DateField(null=True, blank=True)
    irrigated = models.BooleanField(default=False)
    water_supply_mm = models.DecimalField(max_digits=7, decimal_places=1, null=True, blank=True,
                                          help_text='Seasonal irrigation water available (mm)')
    IRRIGATION_METHODS = [('drip', 'Drip'), ('sprinkler', 'Sprinkler'), ('surface', 'Surface / furrow')]
    irrigation_method = models.CharField(max_length=12, blank=True, default='', choices=IRRIGATION_METHODS)
    irrigation_flow_m3h = models.DecimalField(max_digits=7, decimal_places=1, null=True, blank=True,
                                              help_text='Water delivered to the whole farm (m3 per hour)')
    last_irrigation_date = models.DateField(null=True, blank=True)
    soil = models.JSONField(null=True, blank=True,
                            help_text='0-30 cm soil properties fetched from SoilGrids')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'farms'
        ordering = ['name']

    def __str__(self):
        return f"{self.name} ({self.owner.username})"


class FarmActivity(models.Model):
    """What the farmer did (or told us he did not do) on a parcel.

    The watering log drives the soil-water balance of services.irrigation_schedule:
    past days follow the recorded waterings instead of an assumed plan, so a
    forgotten or skipped watering shows up as a real water deficit. Answers to
    the reminders of services.farm_tasks are stored here too (task_key), so a
    question is asked once and the plan changes with the answer.
    """
    KINDS = [('irrigation', 'Irrigation'), ('fertilizer', 'Fertilizer'), ('treatment', 'Treatment'),
             ('scouting', 'Field check'), ('sowing', 'Sowing'), ('harvest', 'Harvest'),
             ('other', 'Other')]
    STATUSES = [('done', 'Done'), ('skipped', 'Not done')]

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name='activities')
    kind = models.CharField(max_length=12, choices=KINDS)
    status = models.CharField(max_length=8, choices=STATUSES, default='done')
    date = models.DateField()
    amount_mm = models.DecimalField(max_digits=6, decimal_places=1, null=True, blank=True,
                                    help_text='Irrigation: water applied (gross mm = L/m2)')
    task_key = models.CharField(max_length=80, blank=True, default='',
                                help_text='Reminder this answers (services.farm_tasks)')
    note = models.CharField(max_length=200, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'farm_activities'
        ordering = ['-date', '-created_at']
        indexes = [models.Index(fields=['farm', 'kind', 'date'], name='farm_act_farm_kind_date')]

    def __str__(self):
        return f"{self.farm_id} {self.kind} {self.status} {self.date}"


class Sensor(models.Model):
    SENSOR_TYPES = [
        ('aws', 'Weather Station'),
        ('soil', 'Soil Moisture'),
        ('water', 'Water Level'),
        ('custom', 'Custom'),
    ]

    id = models.BigAutoField(primary_key=True, db_column='sensor_id')
    name = models.CharField(max_length=200)
    sensor_type = models.CharField(max_length=20, choices=SENSOR_TYPES, default='custom')
    latitude = models.DecimalField(max_digits=10, decimal_places=6)
    longitude = models.DecimalField(max_digits=10, decimal_places=6)
    coverage_radius_km = models.DecimalField(max_digits=8, decimal_places=2, default=10.0)
    region = models.ForeignKey(Region, on_delete=models.SET_NULL, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    description = models.TextField(blank=True, null=True)
    installed_at = models.DateTimeField(auto_now_add=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    # Set for hardware whose readings come from a vendor cloud (e.g. 'smartfarm'),
    # with the vendor's device code; blank for pins added by hand.
    external_source = models.CharField(max_length=30, blank=True, default='')
    external_id = models.CharField(max_length=100, blank=True, default='', db_index=True)
    # Vendor metadata kept as-is: probe depths, field name, status label.
    external_meta = models.JSONField(default=dict, blank=True)
    last_synced_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'sensors'

    def __str__(self):
        return f"{self.name} ({self.get_sensor_type_display()})"


class SoilProbeReading(models.Model):
    """One real measurement from a soil probe: moisture at three depths and soil
    temperature. Depths (cm) live in sensor.external_meta['depths']."""
    sensor = models.ForeignKey(Sensor, on_delete=models.CASCADE, related_name='soil_readings')
    measured_at = models.DateTimeField(db_index=True)
    moisture_1 = models.FloatField(null=True, blank=True, help_text='% at the shallowest depth')
    moisture_2 = models.FloatField(null=True, blank=True, help_text='% at the middle depth')
    moisture_3 = models.FloatField(null=True, blank=True, help_text='% at the deepest depth')
    soil_temp_c = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = 'soil_probe_readings'
        ordering = ['measured_at']
        unique_together = [('sensor', 'measured_at')]

    @property
    def in_soil(self):
        """All three channels read, i.e. the probe is buried and working."""
        return None not in (self.moisture_1, self.moisture_2, self.moisture_3)

    @property
    def root_zone(self):
        vals = [v for v in (self.moisture_1, self.moisture_2, self.moisture_3) if v is not None]
        return sum(vals) / len(vals) if vals else None

    def __str__(self):
        return f"{self.sensor_id} @ {self.measured_at:%Y-%m-%d %H:%M}"


# ============== GRIDDED DROUGHT FORECAST (29 Ichkeul ERA5-Land cells) ==============
class GridCellClimate(models.Model):
    """Monthly climate for one 0.1° Ichkeul grid section (S01..S29).

    precip_mm from CHIRPS v2 daily (summed); everything else is the monthly
    mean of ERA5-Land daily aggregates. Feeds prediction_engine.drought_grid.
    """
    cell = models.CharField(max_length=8, db_index=True)
    month = models.DateField(help_text='First day of the month')
    precip_mm = models.FloatField(null=True, blank=True)
    tmax_c = models.FloatField(null=True, blank=True)
    tmin_c = models.FloatField(null=True, blank=True)
    tmean_c = models.FloatField(null=True, blank=True)
    tdew_c = models.FloatField(null=True, blank=True)
    wind_ms = models.FloatField(null=True, blank=True, help_text='10 m wind speed')
    solar_mj = models.FloatField(null=True, blank=True, help_text='Downward shortwave, MJ/m2/day')
    soil_moisture = models.FloatField(null=True, blank=True, help_text='m3/m3, mean of ERA5-Land layers 1-2')
    precip_era5_mm = models.FloatField(null=True, blank=True, help_text='ERA5-Land total precipitation, summed over the month')
    provisional = models.BooleanField(default=False, help_text='precip_mm is ERA5-Land rain scaled to CHIRPS, until CHIRPS is published')

    class Meta:
        db_table = 'grid_cell_climate'
        ordering = ['cell', 'month']
        unique_together = [('cell', 'month')]

    def __str__(self):
        return f'{self.cell} {self.month:%Y-%m}'


class BasinDailyClimate(models.Model):
    """One day of climate, mean of the Ichkeul basin (sync_daily_climate).

    For display on the Historical page only: the drought indices and the
    forecast are computed from the monthly GridCellClimate.
    """
    day = models.DateField(unique=True)
    rain_mm = models.FloatField(null=True, blank=True)
    rain_source = models.CharField(max_length=8, blank=True, default='',
                                   help_text='CHIRPS; until it is published IMERG, or METEO (Open-Meteo) for the last day')
    weather_source = models.CharField(max_length=8, blank=True, default='',
                                      help_text='ERA5, or METEO (Open-Meteo) until ERA5-Land is published')
    tmax_c = models.FloatField(null=True, blank=True)
    tmin_c = models.FloatField(null=True, blank=True)
    tmean_c = models.FloatField(null=True, blank=True)
    rh_pct = models.FloatField(null=True, blank=True)
    wind_ms = models.FloatField(null=True, blank=True, help_text='10 m wind speed')
    solar_mj = models.FloatField(null=True, blank=True, help_text='Downward shortwave, MJ/m2/day')
    et0_mm = models.FloatField(null=True, blank=True, help_text='FAO-56 reference evapotranspiration')
    soil_moisture = models.FloatField(null=True, blank=True, help_text='m3/m3, mean of ERA5-Land layers 1-2')

    class Meta:
        db_table = 'basin_daily_climate'
        ordering = ['day']

    def __str__(self):
        return f'Basin climate {self.day}'


class DroughtGridForecast(models.Model):
    """One published gridded SPEI forecast run (issue month = last complete data month)."""
    issue_month = models.DateField(unique=True)
    generated_at = models.DateTimeField(auto_now=True)
    model_version = models.CharField(max_length=50)
    payload = models.JSONField(help_text='Per-cell forecasts, skill table and metadata')

    class Meta:
        db_table = 'drought_grid_forecasts'
        ordering = ['-issue_month']

    def __str__(self):
        return f'Drought grid forecast issued {self.issue_month:%Y-%m}'
