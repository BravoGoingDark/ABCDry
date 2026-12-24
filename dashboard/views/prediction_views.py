import json
from decimal import Decimal
from datetime import date
from io import BytesIO
import logging

from django.core.serializers.json import DjangoJSONEncoder
from django.http import Http404, JsonResponse, HttpResponse
from django.shortcuts import render, get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from fpdf import FPDF

from ..models import (
    ObservationYear,
    Region,
    SoilMetrics,
    ClimateMetrics,
    DroughtIndices,
    AgriculturalMetrics,
    RemoteSensingMetrics,
    HydrologyMetrics,
)
from ..services.weather_forecast import (
    get_region_forecast,
    region_point,
    regions_with_coordinates,
)
from .utils import (
    _get_region_stations,
    METRICS_REGISTRY,
    MODEL_MAP,
)

logger = logging.getLogger('django')


def analysis_results(request):
    """Display analysis results and drought risk assessment"""
    def safe_float(val):
        if val is None:
            return None
        try:
            return float(val)
        except Exception:
            return None

    # Honour an explicit region_id from the query string (set by JS region
    # selector), otherwise fall back to the region that actually has data.
    region_id_param = request.GET.get('region_id')
    default_region = None
    if region_id_param:
        try:
            default_region = Region.objects.get(pk=int(region_id_param))
        except (Region.DoesNotExist, ValueError):
            pass
    if default_region is None:
        default_region = (
            Region.objects.filter(name__iexact='Ichkeul').first()
            or Region.objects.filter(climate_metrics__isnull=False).first()
            or Region.objects.filter(drought_indices__isnull=False).first()
            or Region.objects.filter(remote_sensing__isnull=False).first()
            or Region.objects.order_by('name').first()
        )

    latest_soil = SoilMetrics.objects.filter(region=default_region).order_by('-measurement_date').first()
    latest_climate = ClimateMetrics.objects.filter(region=default_region).order_by('-measurement_date').first()
    latest_remote = RemoteSensingMetrics.objects.filter(region=default_region).order_by('-measurement_date').first()
    latest_hydro = HydrologyMetrics.objects.filter(region=default_region).order_by('-measurement_date').first()
    latest_agri = AgriculturalMetrics.objects.filter(region=default_region).order_by('-measurement_date').first()

    from django.db.models import Sum

    rf_30d_agg = ClimateMetrics.objects.filter(
        region=default_region,
        measurement_date__gte=latest_climate.measurement_date - timezone.timedelta(days=30)
    ).aggregate(total=Sum('rainfall_mm'))['total'] if latest_climate and latest_climate.measurement_date else None

    rf_display = safe_float(rf_30d_agg) if rf_30d_agg is not None else safe_float(getattr(latest_climate, 'rainfall_mm', None))
    etc_display = safe_float(getattr(latest_climate, 'evapotranspiration_etc_mmday', None)) or safe_float(getattr(latest_climate, 'evapotranspiration_et0_mmday', None))
    soil_display = safe_float(getattr(latest_soil, 'moisture_content_percent', None))
    stress_val = safe_float(getattr(latest_agri, 'yield_reduction_factor', None))

    # Rainfall, ETc, soil water and crop stress: daily weather + FAO-56
    # balance at the region's centre (the old metric tables are not filled).
    from ..services import region_water
    try:
        water = region_water.balance(default_region)
    except Exception:
        logger.exception('Region water balance failed')
        water = None
    if water:
        rf_display = water['rain_30d_mm']
        etc_display = water['et0_mm_day']
        stress_val = water['stress_pct'] / 100.0

    initial_data = {
        'soil_moisture_pct': soil_display,
        'soil_water_pct': water['soil_water_pct'] if water else None,
        'rainfall_mm': rf_display,
        'ndvi': safe_float(getattr(latest_remote, 'ndvi', None)),
        'etc_mm': etc_display,
        'groundwater_m': safe_float(getattr(latest_hydro, 'groundwater_depth_m', None)),
        'stress_pct': stress_val,
        'temperature_c': safe_float(getattr(latest_climate, 'temperature_mean_c', None)),
        'wind_speed': safe_float(getattr(latest_climate, 'wind_speed_ms', None)),
        'humidity': safe_float(getattr(latest_climate, 'relative_humidity_percent', None)),
        'solar_radiation': safe_float(getattr(latest_climate, 'solar_radiation_mjm2day', None)),
    }

    region_map = {r.name.lower(): r.id for r in Region.objects.all()}
    year_map = {y.label.split()[0]: y.id for y in ObservationYear.objects.all() if y.label.split()[0].isdigit()}
    default_region_id = region_map.get(default_region.name.lower()) if default_region else 1
    default_year_id = year_map.get(str(timezone.now().year), 1)

    soil_qs = list(SoilMetrics.objects.filter(region=default_region).order_by('-measurement_date')[:6])
    soil_qs.reverse()
    if water:
        # Soil water (mm in 1 m of roots) over the last two weeks.
        soil_water_bars = [d['soil_water_mm'] for d in water['days']]
        soil_labels = [date.fromisoformat(d['date']).strftime('%b %d') for d in water['days']]
    elif soil_qs:
        soil_water_vals = [safe_float(s.moisture_content_percent) or 0 for s in soil_qs]
        fc_soil = SoilMetrics.objects.filter(region=default_region, field_capacity_percent__isnull=False).order_by('-measurement_date').first()
        fc_val = float(fc_soil.field_capacity_percent) if fc_soil and fc_soil.field_capacity_percent else 30.0
        soil_water_bars = [min(1.0, v / fc_val) if v > 0 else 0 for v in soil_water_vals]
        soil_labels = [s.measurement_date.strftime('%b %d') if getattr(s, 'measurement_date', None) else '—' for s in soil_qs]
    else:
        clim_qs = list(ClimateMetrics.objects.filter(region=default_region).order_by('-measurement_date')[:6])
        clim_qs.reverse()
        soil_labels = [c.measurement_date.strftime('%b %d') if getattr(c, 'measurement_date', None) else '—' for c in clim_qs]
        rain_vals = [safe_float(c.rainfall_mm) or 0 for c in clim_qs]
        max_rain = max(rain_vals) if rain_vals and max(rain_vals) > 0 else 50.0
        soil_water_bars = [round(min(1.0, v / max_rain), 2) for v in rain_vals]
    while len(soil_water_bars) < 6:
        soil_water_bars.append(0)
    while len(soil_labels) < 6:
        soil_labels.append('—')

    # Every drought-risk number on the page (cards, gauge, drivers, trend,
    # forecast table, station markers) comes from the published grid +
    # scenario forecast, the same one the Forecast page map shows.
    from ..services import grid_risk
    grid = grid_risk.summary()
    head = grid.get('headline') or {}
    # Needle angle for the semicircle gauge: -90° points fully left (score 0),
    # +90° points fully right (score 100). No score => straight down (0°).
    risk_needle_deg = (round(-90 + (head['score'] / 100.0) * 180, 1)
                       if head.get('score') is not None else 0)

    year_choices = [(y.label.split()[0], y.label) for y in ObservationYear.objects.all() if y.label.split()[0].isdigit()]

    stations_data = _get_region_stations(default_region, default_year_id)

    context = {
        'regions': Region.objects.all(),
        'years': year_choices,
        'now_year': str(timezone.now().year),
        'initial_data_json': json.dumps(initial_data, cls=DjangoJSONEncoder),
        'region_map_json': json.dumps(region_map),
        'year_map_json': json.dumps(year_map),
        'default_region_id': default_region_id,
        'default_region_name': default_region.name if default_region else 'Bizerte',
        'default_year_id': default_year_id,
        'soil_water_bars': json.dumps(soil_water_bars),
        # Bars in mm out of the root zone's capacity, or (old tables) shares of 1.
        'soil_water_scale': json.dumps({'max': water['taw_mm'], 'factor': 1} if water else {'max': 100, 'factor': 100}),
        'grid': grid,
        'grid_json': json.dumps(grid, cls=DjangoJSONEncoder),
        'risk_needle_deg': risk_needle_deg,
        'soil_water_labels': soil_labels,
        'stations': stations_data,
        'stations_json': json.dumps(stations_data, cls=DjangoJSONEncoder),
    }
    return render(request, 'dashboard/analysis.html', context)


def analysis_export_csv(request):
    """Export a comprehensive analysis report for a region/year as PDF."""
    region_id = request.GET.get('region_id')
    year_id = request.GET.get('year_id')

    if not region_id or not year_id:
        return HttpResponse('Missing region_id or year_id', status=400)

    try:
        region = Region.objects.get(pk=region_id)
        year = ObservationYear.objects.get(pk=year_id)
    except (Region.DoesNotExist, ObservationYear.DoesNotExist):
        return HttpResponse('Invalid region or year', status=404)

    # Same drought risk as the analysis and Forecast pages: the grid forecast.
    from ..services import grid_risk
    grid = grid_risk.summary()

    latest_soil = SoilMetrics.objects.filter(region=region, year=year).order_by('-measurement_date').first()
    latest_climate = ClimateMetrics.objects.filter(region=region, year=year).order_by('-measurement_date').first()
    latest_rs = RemoteSensingMetrics.objects.filter(region=region, year=year).order_by('-measurement_date').first()
    latest_hydro = HydrologyMetrics.objects.filter(region=region, year=year).order_by('-measurement_date').first()
    latest_agri = AgriculturalMetrics.objects.filter(region=region, year=year).order_by('-measurement_date').first()
    latest_di = DroughtIndices.objects.filter(region=region, year=year).order_by('-measurement_date').first()

    today_str = date.today().isoformat()
    explanation = grid.get('insight') or grid.get('message') or ''

    def _fmt(val):
        if val is None:
            return '-'
        if isinstance(val, (Decimal, float, int)):
            return str(round(float(val), 2))
        return str(val)

    def _pdf_str(s):
        if not s:
            return ''
        try:
            s.encode('latin-1')
            return s
        except UnicodeEncodeError:
            import unicodedata
            return unicodedata.normalize('NFKD', s).encode('ascii', 'ignore').decode('ascii')

    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    w = pdf.w - pdf.l_margin - pdf.r_margin

    pdf.set_font('Helvetica', 'B', 18)
    pdf.cell(w, 12, 'Drought Analysis Report', border=0, align='C')
    pdf.ln(14)

    pdf.set_font('Helvetica', 'B', 13)
    pdf.set_fill_color(230, 240, 255)
    pdf.cell(w, 8, '1. Report Summary', border=0, fill=True)
    pdf.ln(10)

    pdf.set_font('Helvetica', '', 10)
    def _risk_row(r):
        if not r or r.get('score') is None:
            return 'N/A'
        extra = f", drought chance {round(100 * r['p_drought'])}%" if r.get('p_drought') is not None else ''
        skill = '' if r.get('skilful', True) else ' - no verified skill, climate range only'
        return f"{r['level']} ({r['score']}/100), SPEI {r['spei']:+.2f}{extra}{skill}"

    summary_rows = [
        ('Region', region.name),
        ('Year', year.label),
        ('Export Date', today_str),
    ]
    if grid.get('available'):
        summary_rows.append(('Drought index', f"{grid['scale_label']}, Ichkeul basin "
                                              f"({grid['n_cells']} cells), data to {grid['issue_month'][:7]}"))
        if grid.get('observed'):
            summary_rows.append((f"Observed {grid['observed']['month']}", _risk_row(grid['observed'])))
        for r in grid['leads'][:3]:
            summary_rows.append((f"Forecast {r['target_month'][:7]}", _risk_row(r)))
    else:
        summary_rows.append(('Drought risk', grid.get('message') or 'N/A'))
    for label, value in summary_rows:
        pdf.set_font('Helvetica', 'B', 10)
        pdf.cell(50, 7, label, border=0)
        pdf.set_font('Helvetica', '', 10)
        pdf.cell(w - 50, 7, _pdf_str(value), border=0)
        pdf.ln(7)

    pdf.ln(4)

    pdf.set_font('Helvetica', 'B', 13)
    pdf.set_fill_color(230, 240, 255)
    pdf.cell(w, 8, '2. Key Drought Drivers', border=0, fill=True)
    pdf.ln(10)

    rows = grid.get('drivers') or []
    pdf.set_font('Helvetica', '', 9)
    if rows:
        head = grid['headline']
        pdf.multi_cell(w, 5, _pdf_str(
            f"What moves the {grid['scale_label']} forecast for {head['target_month'][:7]}, in SPEI units "
            f"(negative = drier), area-weighted over the basin. From the companion linear model, whose own "
            f"estimate is {head['ridge_spei']:+.2f}." if head.get('ridge_spei') is not None else
            f"What moves the {grid['scale_label']} forecast for {head['target_month'][:7]}, in SPEI units "
            f"(negative = drier), area-weighted over the basin."))
        pdf.ln(2)
    pdf.set_font('Helvetica', 'B', 9)
    pdf.set_fill_color(200, 215, 240)
    col_w = [w * 0.62, w * 0.18, w * 0.20]
    for i, h in enumerate(['Driver', 'Effect (SPEI)', 'Direction']):
        pdf.cell(col_w[i], 7, h, border=1, fill=True, align='C')
    pdf.ln()
    pdf.set_font('Helvetica', '', 9)
    if not rows:
        pdf.cell(w, 6, '  No driver attribution available for this forecast.', border=1)
        pdf.ln()
    for i, d in enumerate(rows):
        fill = (i % 2 == 0)
        if fill:
            pdf.set_fill_color(245, 248, 252)
        pdf.cell(col_w[0], 6, _pdf_str(f"  {d['label']}"), border=1, fill=fill)
        pdf.cell(col_w[1], 6, f"{d['effect']:+.2f}", border=1, fill=fill, align='C')
        pdf.cell(col_w[2], 6, 'drier' if d['effect'] < 0 else 'wetter', border=1, fill=fill, align='C')
        pdf.ln()

    pdf.ln(6)

    pdf.set_font('Helvetica', 'B', 13)
    pdf.set_fill_color(230, 240, 255)
    pdf.cell(w, 8, '3. Drought Insight', border=0, fill=True)
    pdf.ln(10)

    pdf.set_font('Helvetica', '', 10)
    pdf.set_fill_color(252, 252, 252)
    pdf.multi_cell(w, 6, _pdf_str(explanation) if explanation else 'No insight available.', border=0, fill=True)
    pdf.ln(6)

    pdf.set_font('Helvetica', 'B', 13)
    pdf.set_fill_color(230, 240, 255)
    pdf.cell(w, 8, '4. Current Metrics Snapshot', border=0, fill=True)
    pdf.ln(10)

    snapshots = [
        ('Soil', 'Moisture (%)', latest_soil.moisture_content_percent if latest_soil else None),
        ('Soil', 'Field Capacity (%)', latest_soil.field_capacity_percent if latest_soil else None),
        ('Soil', 'Wilting Point (%)', latest_soil.wilting_point_percent if latest_soil else None),
        ('Soil', 'Sand Ratio', latest_soil.sand_ratio if latest_soil else None),
        ('Soil', 'Clay Ratio', latest_soil.clay_ratio if latest_soil else None),
        ('Soil', 'Organic Matter (%)', latest_soil.organic_matter_percent if latest_soil else None),
        ('Climate', 'Rainfall (mm)', latest_climate.rainfall_mm if latest_climate else None),
        ('Climate', 'Max Temperature (C)', latest_climate.temperature_max_c if latest_climate else None),
        ('Climate', 'Min Temperature (C)', latest_climate.temperature_min_c if latest_climate else None),
        ('Climate', 'Mean Temperature (C)', latest_climate.temperature_mean_c if latest_climate else None),
        ('Climate', 'Humidity (%)', latest_climate.relative_humidity_percent if latest_climate else None),
        ('Climate', 'Wind Speed (m/s)', latest_climate.wind_speed_ms if latest_climate else None),
        ('Climate', 'ET0 (mm/day)', latest_climate.evapotranspiration_et0_mmday if latest_climate else None),
        ('Climate', 'ETc (mm/day)', latest_climate.evapotranspiration_etc_mmday if latest_climate else None),
        ('Drought Indices', 'SPI (1-month)', latest_di.spi_1month if latest_di else None),
        ('Drought Indices', 'SPEI (1-month)', latest_di.spei_1month if latest_di else None),
        ('Drought Indices', 'PDSI', latest_di.pdsi_value if latest_di else None),
        ('Remote Sensing', 'NDVI', latest_rs.ndvi if latest_rs else None),
        ('Remote Sensing', 'LST (C)', latest_rs.land_surface_temperature_c if latest_rs else None),
        ('Remote Sensing', 'Satellite SM (%)', latest_rs.satellite_soil_moisture_percent if latest_rs else None),
        ('Hydrology', 'Precipitation (mm)', latest_hydro.precipitation_mm if latest_hydro else None),
        ('Hydrology', 'Groundwater Depth (m)', latest_hydro.groundwater_depth_m if latest_hydro else None),
        ('Hydrology', 'Runoff (mm)', latest_hydro.runoff_mm if latest_hydro else None),
        ('Hydrology', 'River Flow (m3/s)', latest_hydro.river_flow_m3s if latest_hydro else None),
        ('Agriculture', 'Growth Stage', latest_agri.growth_stage.name if latest_agri and hasattr(latest_agri.growth_stage, 'name') else (latest_agri.growth_stage if latest_agri else None)),
        ('Agriculture', 'Crop Coefficient (Kc)', latest_agri.crop_coefficient_kc if latest_agri else None),
        ('Agriculture', 'Water Requirement (mm/day)', latest_agri.crop_water_requirement_mmday if latest_agri else None),
        ('Agriculture', 'Yield Reduction Factor', latest_agri.yield_reduction_factor if latest_agri else None),
    ]

    pdf.set_font('Helvetica', 'B', 9)
    pdf.set_fill_color(200, 215, 240)
    sc_w = [w * 0.22, w * 0.52, w * 0.26]
    for i, h in enumerate(['Category', 'Metric', 'Value']):
        pdf.cell(sc_w[i], 7, h, border=1, fill=True, align='C')
    pdf.ln()

    pdf.set_font('Helvetica', '', 8)
    for i, (cat, metric, val) in enumerate(snapshots):
        fill = (i % 2 == 0)
        if fill:
            pdf.set_fill_color(245, 248, 252)
        pdf.cell(sc_w[0], 5, f'  {cat}', border=1, fill=fill)
        pdf.cell(sc_w[1], 5, f'  {metric}', border=1, fill=fill)
        pdf.cell(sc_w[2], 5, _fmt(val), border=1, fill=fill, align='C')
        pdf.ln()

    pdf.ln(6)

    pdf.set_font('Helvetica', 'B', 13)
    pdf.set_fill_color(230, 240, 255)
    pdf.cell(w, 8, '5. Daily Time Series Data', border=0, fill=True)
    pdf.ln(10)

    pdf.set_font('Helvetica', '', 10)
    pdf.multi_cell(w, 6, 'The full daily time series with all metric columns and risk scores is included in the attached CSV file (same filename with .csv extension).', border=0)
    pdf.ln(4)

    pdf.set_font('Helvetica', 'I', 8)
    pdf.cell(w, 5, f'Generated by ABC Basin Drought Early Warning System on {today_str}', align='C')

    buffer = BytesIO()
    pdf.output(buffer)
    buffer.seek(0)
    response = HttpResponse(buffer, content_type='application/pdf')
    fname = f'analysis_{region.name.lower()}_{year.label.split()[0]}'
    response['Content-Disposition'] = f'attachment; filename="{fname}.pdf"'
    return response


def calculations_view(request):
    """Latest value of every metric, relative to its normal / previous reading / last year."""
    from django.db.models import Count
    from ..services.relative_metrics import build_sections

    rid = request.GET.get('region_id')
    if rid:
        if not rid.isdigit():   # 'abc' reached the pk lookup and raised (HTTP 500)
            raise Http404('Unknown region')
        region = get_object_or_404(Region, pk=rid)
    else:
        # default to the region with the most climate records, so the page opens with data
        busiest = (ClimateMetrics.objects.values('region').annotate(n=Count('id'))
                   .order_by('-n').first())
        region = (Region.objects.filter(pk=busiest['region']).first() if busiest else None) \
            or Region.objects.order_by('name').first()
    snap_date = request.GET.get('snap_date') or ''
    try:
        snap_date = date.fromisoformat(snap_date[:10]).isoformat() if snap_date else ''
    except ValueError:      # not a date (DAST: any text here was an HTTP 500)
        snap_date = ''

    sections, missing = build_sections(region, snap_date or None) if region else ([], [])

    context = {
        'regions': Region.objects.order_by('name'),
        'calc_sections': sections,
        'missing_metrics': missing,
        'metrics_json': json.dumps([
            {'key': k, 'label': lbl, 'unit': u, 'category': str(cat)}
            for k, m, f, lbl, u, cat in METRICS_REGISTRY if m is not None and f != 'growth_stage'
        ], ensure_ascii=False, default=str),
        'selected_region': region,
        'snap_date': snap_date,
    }
    return render(request, 'dashboard/calculations.html', context)


def calculations_chart_api(request):
    """Time series for one metric, averaged per date; ``mode=relative`` returns
    departures from each calendar month's normal instead of raw values."""
    from django.db.models import Avg
    from ..services.relative_metrics import relative_series

    region_id = request.GET.get('region_id')
    metric = request.GET.get('metric')
    date_from = request.GET.get('date_from')
    date_to = request.GET.get('date_to')
    relative = request.GET.get('mode') == 'relative'

    if not all([region_id, metric]):
        return JsonResponse({'error': 'region_id and metric required'}, status=400)

    region = get_object_or_404(Region, pk=region_id)

    reg_entry = next((e for e in METRICS_REGISTRY if e[0] == metric), None)
    if not reg_entry:
        return JsonResponse({'error': f'Unknown metric: {metric}'}, status=400)

    _key, model_name, field_name, label, unit, cat = reg_entry
    if model_name is None:
        return JsonResponse({'error': 'Derived metrics not available as time-series'}, status=400)

    rows = (MODEL_MAP[model_name].objects
            .filter(region=region, **{f'{field_name}__isnull': False})
            .values('measurement_date').annotate(v=Avg(field_name))
            .order_by('measurement_date'))
    dates, values = [], []
    for row in rows:
        d = row['measurement_date']
        dates.append(d.date() if hasattr(d, 'date') else d)
        values.append(float(row['v']))

    if relative and values:
        # normals come from the full record, then the requested range is cut out
        values, unit = relative_series(dates, values, field_name)

    lo = date.fromisoformat(date_from) if date_from else None
    hi = date.fromisoformat(date_to) if date_to else None
    keep = [i for i, d in enumerate(dates) if (not lo or d >= lo) and (not hi or d <= hi)]

    return JsonResponse({
        'metric': metric,
        'label': str(label),
        'unit': unit,
        'category': str(cat),
        'mode': 'relative' if relative else 'values',
        'dates': [dates[i].isoformat() for i in keep],
        'values': [values[i] for i in keep],
    })


def calculations_data(request):
    """Return sample time-series data for calculations charts (JSON)."""
    from datetime import datetime, timedelta

    today = datetime.utcnow().date()
    dates = [(today - timedelta(days=i)).isoformat() for i in reversed(range(7))]

    soil_awc = [100, 98, 96, 95, 94, 93, 92]
    climate_temp = [22.1, 22.5, 23.0, 24.2, 25.0, 24.7, 24.5]
    climate_et0 = [3.5, 3.8, 4.0, 4.1, 4.3, 4.0, 4.2]
    drought_spi1 = [-0.2, -0.3, -0.4, -0.6, -0.8, -0.9, -1.0]

    payload = {
        'dates': dates,
        'soil': {
            'labels': dates,
            'awc_mm': soil_awc,
        },
        'climate': {
            'labels': dates,
            'temperature_c': climate_temp,
            'et0_mm_day': climate_et0,
        },
        'drought': {
            'labels': dates,
            'spi1': drought_spi1,
        }
    }
    return JsonResponse(payload)


def drought_prediction_api(request):
    """Drought risk for the analysis page, from the published grid forecast.

    The risk, its range and its drivers come from the scenario ensemble and the
    companion ridge model (services/grid_risk). Alongside it: the newest soil
    probe reading (a measurement, when a probe exists) and the anomaly signals
    of services/risk_breakdown. Nothing here is a model score of its own.
    """
    region_id = request.GET.get('region_id')
    year_id = request.GET.get('year_id')

    if region_id:
        region = get_object_or_404(Region, pk=region_id)
    else:
        region = Region.objects.filter(name='Ichkeul').first() or Region.objects.order_by('name').first()
    if year_id:
        year = get_object_or_404(ObservationYear, pk=year_id)
    else:
        year = (ObservationYear.objects.filter(label=str(timezone.localdate().year)).first()
                or ObservationYear.objects.order_by('-label').first())
    if region is None:
        return JsonResponse({'success': False, 'error': 'No region.'}, status=400)

    from ..services import grid_risk, risk_breakdown
    drought_risk = grid_risk.summary()
    try:
        breakdown = risk_breakdown.build(region)
    except Exception as exc:                 # Earth Engine or grid data unavailable
        logger.warning('Risk breakdown unavailable: %s', exc)
        breakdown = None

    return JsonResponse({
        'success': True,
        'source': 'grid',
        'prediction': {
            'region': region.name,
            'year': year.label if year else None,
            'generated_at': drought_risk.get('generated_at'),
            'stations': _get_region_stations(region, year),
            'drought_risk': drought_risk,
            'current': _latest_probe_moisture(),
            'drivers': {'breakdown': breakdown} if breakdown else {},
        },
    })


def _latest_probe_moisture():
    """Newest soil-probe reading: mean moisture of its depths (% vol), or nothing."""
    from ..models import SoilProbeReading
    r = SoilProbeReading.objects.order_by('-measured_at').first()
    if r is None:
        return {}
    vals = [v for v in (r.moisture_1, r.moisture_2, r.moisture_3) if v is not None]
    if not vals:
        return {}
    return {'soil_moisture_pct': round(sum(vals) / len(vals), 1),
            'measured_at': r.measured_at.isoformat(), 'source': 'soil probe'}


# ============== CROP RECOMMENDATION API ==============
@require_http_methods(['GET'])
def crop_recommendation_api(request):
    """Rank crops by suitability for a region.

    GET /api/crop-recommendations/?region=<id>
        [&month=1-12]                  flag crops that can be sown that month
        [&mode=rainfed|irrigated]
        [&scenario=auto|normal|dry]    auto = dry when the SPEI T+1 outlook warns
        [&water_mm=<seasonal supply>]  irrigated only: gross water available
    """
    from ..models import Region
    from ..services import crop_suitability as cs

    try:
        region = Region.objects.get(id=int(request.GET.get('region', '')))
    except (ValueError, Region.DoesNotExist):
        return JsonResponse({'error': 'Unknown or missing ?region=<id>'}, status=400)

    mode = request.GET.get('mode', 'rainfed')
    scenario = request.GET.get('scenario', 'auto')
    if mode not in ('rainfed', 'irrigated') or scenario not in ('auto', 'normal', 'dry'):
        return JsonResponse({'error': 'mode must be rainfed|irrigated, scenario auto|normal|dry'}, status=400)
    try:
        month = int(request.GET['month']) if request.GET.get('month') else None
        water_mm = float(request.GET['water_mm']) if request.GET.get('water_mm') else None
    except ValueError:
        return JsonResponse({'error': 'month and water_mm must be numbers'}, status=400)
    if month is not None and not 1 <= month <= 12:
        return JsonResponse({'error': 'month must be 1-12'}, status=400)

    clim = cs.region_climatology(region)
    if clim is None:
        return JsonResponse({'error': f'Not enough climate history for {region.name}'}, status=404)
    soil = cs.region_soil(region)
    outlook = None
    if scenario == 'auto':
        scenario, outlook = cs.drought_scenario(region)

    ranking = cs.rank_crops(clim, soil, month=month, mode=mode, scenario=scenario,
                            water_supply_mm=water_mm)
    return JsonResponse({
        'region': region.name,
        'region_id': region.id,
        'mode': mode,
        'scenario': scenario,
        'drought_outlook_t1': outlook,
        'climate_period': clim['_meta']['years'],
        'soil': soil,
        'soil_note': None if soil else 'No soil data: run "python manage.py fetch_soilgrids"; pH/texture not scored.',
        'crops': ranking,
    })


# ============== LIVE WEATHER FORECAST API ==============
@require_http_methods(["GET"])
def weather_forecast_api(request):
    """Live daily temperature + rainfall forecast for one region.

    GET /api/weather-forecast/?region=<id>[&days=16]

    Server-side proxy to Open-Meteo with a 30-minute cache. The browser never
    calls the third-party service directly.
    """
    try:
        days = int(request.GET.get("days", 16))
    except (TypeError, ValueError):
        days = 16
    days = max(1, min(days, 16))

    region = None
    region_id = request.GET.get("region")
    if region_id:
        try:
            region = Region.objects.filter(pk=int(region_id)).first()
        except (TypeError, ValueError):
            region = None
        if region is None:
            return JsonResponse({"error": "Unknown region."}, status=404)
    else:
        region = Region.objects.filter(
            latitude__isnull=False, longitude__isnull=False
        ).order_by("name").first()
        if region is None:
            region = Region.objects.order_by("name").first()

    if region is None:
        return JsonResponse({"error": "No regions configured."}, status=400)
    if region_point(region) is None:
        return JsonResponse(
            {"error": "This region has no coordinates; forecasts are unavailable."},
            status=400,
        )

    payload = get_region_forecast(region, days=days)
    status = 502 if payload and payload.get("error") else 200
    return JsonResponse(payload or {"error": "Weather forecast unavailable."},
                        status=status)


# ============== GRIDDED DROUGHT FORECAST API ==============
def drought_grid_payload():
    """The published grid forecast with the website's extras, or None when none is built.

    Shared by the website API and the farmer app's API so both show the same map.
    """
    from ..models import DroughtGridForecast
    run = DroughtGridForecast.objects.first()
    if run is None:
        return None
    payload = dict(run.payload)
    payload['generated_at'] = run.generated_at.isoformat()
    issue = run.issue_month
    today = timezone.now().date()
    payload['months_behind_today'] = (today.year - issue.year) * 12 + today.month - issue.month
    # Same headline view, 0-100 scores and basin drivers as the analysis page.
    from ..services import grid_risk
    payload.update(grid_risk.outlook_extras(payload, today))
    return payload


@require_http_methods(['GET'])
def drought_grid_api(request):
    """Latest 29-cell SPEI forecast for Ichkeul (built by `manage.py build_drought_grid`)."""
    payload = drought_grid_payload()
    if payload is None:
        return JsonResponse({'error': 'No gridded drought forecast has been built yet. '
                                      'Run: python manage.py build_drought_grid'}, status=404)
    return JsonResponse(payload)


# ============== SPEI OUTLOOK PAGE ==============
def spei_outlook_view(request):
    """SPEI drought outlook page: the gridded scenario forecast (loaded by the
    page from /api/drought-grid/) and a 16-day Open-Meteo weather forecast."""
    # Live 16-day weather forecast (Open-Meteo). Rendered server-side first,
    # then refreshed in place by the region selector via /api/weather-forecast/.
    weather_regions = regions_with_coordinates()
    weather_region = None
    requested_region = request.GET.get("weather_region")
    if requested_region:
        weather_region = next(
            (r for r in weather_regions if str(r.id) == str(requested_region)),
            None,
        )
    if weather_region is None and weather_regions:
        weather_region = weather_regions[0]
    weather = get_region_forecast(weather_region, days=16) if weather_region else None

    return render(request, 'dashboard/spei_outlook.html',
                  {'weather_regions': weather_regions,
                   'weather_region': weather_region,
                   'weather': weather})


# ============== PLANTING CALENDAR & AGRO-CLIMATIC OUTLOOK ==============
def planting_calendar_view(request):
    """Adaptive Planting Window Calendar & Agro-Climatic Outlook view."""
    from ..models import Region

    regions = Region.objects.filter(latitude__isnull=False).order_by('name')
    region_id = request.GET.get('region')
    selected_region = None
    if region_id:
        try:
            selected_region = Region.objects.get(id=int(region_id))
        except (ValueError, Region.DoesNotExist):
            selected_region = None
    if not selected_region and regions.exists():
        selected_region = regions.first()

    return render(request, 'dashboard/calendar.html', {
        'regions': regions,
        'selected_region': selected_region,
        'active_page': 'calander',
    })


# ============== FARMER ASSISTANT PAGE ==============
def assistant_page_view(request):
    """Farmer assistant chat page (advice grounded in live SPEI data)."""
    from ..models import Region

    regions = Region.objects.filter(latitude__isnull=False).order_by('name')
    return render(request, 'dashboard/assistant.html', {'regions': regions})


# ============== FARMER ASSISTANT API ==============
@require_http_methods(['GET', 'POST'])
def assistant_chat_api(request):
    """Farmer assistant chat endpoint.

    POST JSON: {"question": str, "region_id": int?, "crop": str?, "lang": "en|fr|ar",
                "history": [{role, content}]?, "conversation": {crop, region_name, intent}?}
    Returns:   {answer, intent, crop, region, from_cache, facts, sources, understood}
    """
    import json as _json
    from ..models import Farm
    from ..services.farmer_assistant import get_assistant_answer, suggestions

    def own_farm(farm_id):
        """The asking user's own farm (never another farmer's)."""
        if not farm_id or not request.user.is_authenticated:
            return None
        try:
            return Farm.objects.select_related('region').filter(owner=request.user, pk=int(farm_id)).first()
        except (TypeError, ValueError):
            return None

    if request.method == 'GET':
        lang = request.GET.get('lang', 'en')
        return JsonResponse({'suggestions': suggestions(lang, farm=own_farm(request.GET.get('farm')))})

    try:
        payload = _json.loads(request.body or b'{}')
    except Exception:
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    question = payload.get('question')
    if not isinstance(question, str) or not question.strip():
        return JsonResponse({'error': 'question is required (text)'}, status=400)
    lang = payload.get('lang')
    lang = lang if isinstance(lang, str) and lang else (getattr(request, 'LANGUAGE_CODE', None) or 'en')
    region_id = payload.get('region_id')
    crop = payload.get('crop')
    history = payload.get('history')
    conversation = payload.get('conversation')
    farm = own_farm(payload.get('farm_id'))

    try:
        result = get_assistant_answer(question, region_id=region_id, crop=crop,
                                      lang=lang, use_llm=True, history=history,
                                      conversation=conversation, farm=farm)
    except Exception:                                  # noqa: BLE001  (never a 500 for a chat message)
        import logging
        logging.getLogger(__name__).exception('assistant chat failed')
        return JsonResponse({'error': 'the assistant is temporarily unavailable'}, status=503)
    if not result.get('suggestions'):
        result['suggestions'] = suggestions(lang, farm=farm)
    return JsonResponse(result)
