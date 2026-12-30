# Graph Report - apwrs-ABCDryBasin  (2026-12-30)

## Corpus Check
- 237 files · ~368,694 words
- Verdict: corpus is large enough that graph structure adds value.
- Unclassified: 79 file(s) not represented in the graph (top: .nc 13, .xml 11, (none) 9)

## Summary
- 4337 nodes · 8368 edges · 222 communities (163 shown, 59 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 493 edges (avg confidence: 0.89)
- Token cost: 0 input · 0 output

## Graph Freshness
- Built from commit: `5992d2a9`
- Run `git rev-parse HEAD` and compare to check if the graph is stale.
- Run `graphify update .` after code changes (no API cost).

## Community Hubs (Navigation)
- turf.min.js
- water_tab.dart
- irrigation_schedule.py
- AssistantNluTests
- pandas
- re
- views/__init__.py
- l
- drought_map.dart
- test_role_sweep.py
- farm_qa.py
- prediction_views.py
- Agricultural Metrics Dashboard - Quick Start Guide
- Command
- map_tiles.py
- Data Ingestion Implementation Guide
- historical_observations_api
- Agricultural Metrics Dashboard - Implementation Guide
- weather_fallback.py
- Database Setup Guide
- o
- ============================================================================
- ============================================================================
- 2. QUERY EXAMPLES & ANALYTICS
- Region
- jd
- ============================================================================
- format.dart
- 2. Platform Navigation and Main Pages
- history_series.py
- Implementation Summary - Agricultural Metrics Dashboard
- build_ar_mo.py
- seed_render_data.py
- math
- django_db
- ============================================================================
- leaflet.js
- 3. Category details
- AssistantGroundingTests
- a
- soil_water_chart.dart
- assistant_nlu.py
- farms_api
- fx.dart
- context_processors.py
- spei_outlook_weather.js
- farm_map.dart
- boundary_screen.dart
- je
- math
- Comprehensive Agronomic & Drought Management Field Guide
- Automated Data Gathering Setup Guide
- farm_tasks.py
- How the Drought Risk Score Works (Simple Terms)
- build_facts
- numpy
- sentinel_tiles.py
- t
- auth_widgets.dart
- Automated Data Gathering - QUICK START
- requests
- RetrievalIndexTests
- rag_config
- tests.py
- sentinel_tiles.py
- next_actions.dart
- api.dart
- retrieval.py
- assistant_brain.py
- json
- drought_grid_map.js
- services
- Jt
- irrigation_calendar.dart
- Command
- farm_tasks
- mn
- ba
- ._fetch
- Command
- FarmerRoleTests
- _scope_notes
- PHASE 2: DATABASE CREATION & CONFIGURATION
- ClimateLayerTests
- tasks.py
- e
- p
- farm_activities_api
- drought_components
- TABLE OF CONTENTS
- 11. APPENDIX: FORMULA REFERENCE
- 2. METRIC GROUP 1: SOIL METRICS
- F
- prediction_views.py
- grid_risk.py
- CombinedDroughtIndicatorTests
- FarmActivityAndTasksTests
- 3. METRIC GROUP 2: CLIMATE METRICS
- 6. METRIC GROUP 5: REMOTE SENSING METRICS
- ============================================================================
- calculate_wilting_point
- test_assistant_brain.py
- cell_drought
- 7. METRIC GROUP 6: HYDROLOGY METRICS
- 8. HOW AI PREDICTS DROUGHT
- 1.1 Environment Setup
- chat_completion
- build_assistant_index.py
- app_test.dart
- _app_assets
- 0025_dedupe_speiforecasts.py
- task
- chat_tab.dart
- 5. METRIC GROUP 4: AGRICULTURAL METRICS
- ============================================================================
- PHASE 3: CONNECTION POOLING SETUP
- legend
- d
- oi
- os
- 4. METRIC GROUP 3: DROUGHT INDICES
- PHASE 4: BACKUP & RECOVERY SETUP
- PHASE 5: DJANGO CONFIGURATION
- PHASE 6: PERFORMANCE OPTIMIZATION
- CURSORAGRI
- numpy
- FarmerSignupForm
- geo.dart
- crop_tab.dart
- agri_dashboard/urls.py
- g
- RetrievalDataDigestTests
- rt
- PHASE 7: VERIFICATION & TESTING
- PHASE 8: CUTOVER & GO-LIVE
- SmartFarmParsingTests
- region_water.py
- retrieval.py
- bi
- cdi.dart
- SimpleTestCase
- CLAUDE.md
- drought_grid.py
- startup_automation.sh
- make_app_icons.py
- run_screens.py
- FarmAssistantAnswerTests
- format.dart
- WeatherForecastApiTests
- mobile_login_api
- match_threat
- auth_views.py
- widgets.dart
- FarmerTranslationTests
- django_db
- sync
- warm_map_layers.py
- weather_forecast.py
- fe
- answer_question
- numpy
- farm_settings_screen.dart
- Command
- IrrigationScheduleTests
- crop_suitability.py
- fao56_et0
- home_screen.dart
- dependencies
- manifest.json
- 2. Questions and answers
- TestCase
- benchmark_drought_grid.py
- _Model
- prepare_frame
- UserRoleTests
- conftest.py
- NavbarCountryLocationTests
- Command
- sitecustomize.py
- embed_texts
- AppDelegate
- DashboardDataContractTests
- NoFakeSensorTests
- farmer_sw.js
- smartfarm.py
- download_metric_template
- SentinelTileTests
- MobileTokenLoginTests
- analysis_options.yaml
- FlutterActivity
- APWRS Farmer (Flutter)
- LaunchImage.imageset/README.md
- AssistantRobustnessTests
- farmer_views.py
- i
- 0010_region_add_missing_fields.py
- RetrievalIndexTests
- APWRS-speech.md

## God Nodes (most connected - your core abstractions)
1. `Region` - 62 edges
2. `ClimateMetrics` - 39 edges
3. `ObservationYear` - 39 edges
4. `a()` - 36 edges
5. `l()` - 34 edges
6. `o()` - 32 edges
7. `f()` - 32 edges
8. `DroughtIndices` - 31 edges
9. `Command` - 30 edges
10. `RemoteSensingMetrics` - 30 edges

## Surprising Connections (you probably didn't know these)
- `4. Verification protocol` --references--> `DroughtGridTests`  [INFERRED]
  docs/DROUGHT_GRID_FORECAST.md → dashboard/tests.py
- `🛰️ Method 4: Google Earth Engine (Real Satellite Data)` --references--> `DroughtIndices`  [INFERRED]
  docs/DATAINGEST_GUIDE.md → dashboard/models.py
- `3.7 SAST (Semgrep, Bandit, detect-secrets)` --references--> `SentinelUnavailable`  [INFERRED]
  docs/test-report.md → dashboard/services/sentinel_tiles.py
- `2. Data (per cell, monthly, Jan 1981 → last complete CHIRPS month)` --references--> `GridCellClimate`  [INFERRED]
  docs/DROUGHT_GRID_FORECAST.md → dashboard/models.py
- `8. Operations` --references--> `DroughtGridForecast`  [INFERRED]
  docs/DROUGHT_GRID_FORECAST.md → dashboard/models.py

## Import Cycles
- None detected.

## Communities (222 total, 59 thin omitted)

### Community 0 - "turf.min.js"
Cohesion: 0.03
Nodes (58): au(), Bg(), bs(), ca(), Ct(), ds(), dt(), du() (+50 more)

### Community 1 - "water_tab.dart"
Cohesion: 0.04
Nodes (46): build, _preview, _account, build, createState, _edit, farmId, initState (+38 more)

### Community 2 - "irrigation_schedule.py"
Cohesion: 0.08
Nodes (20): _add_month(), build_schedule(), crop_state(), cs_awc_taw(), _event(), _interval(), _month_need(), monthly_outlook() (+12 more)

### Community 3 - "AssistantNluTests"
Cohesion: 0.11
Nodes (6): clarification(), classify_intent(), needs_clarification(), region_option(), AssistantNluTests, _FakeRegion

### Community 4 - "pandas"
Cohesion: 0.10
Nodes (16): ExcelImportForm, ajax_upload_file(), _get_or_create_crop(), _get_or_create_year(), _get_region(), _import_agricultural_metrics(), _import_climate_metrics(), _build_record() (+8 more)

### Community 5 - "re"
Cohesion: 0.17
Nodes (13): cell_xml(), esc(), load_sheet(), rowxml(), T(), write_xlsx(), cell_xml(), esc() (+5 more)

### Community 6 - "views/__init__.py"
Cohesion: 0.03
Nodes (78): AgriculturalMetricsForm, Meta, ClimateMetricsForm, Meta, DroughtIndicesForm, Meta, HydrologyMetricsForm, Meta (+70 more)

### Community 7 - "l"
Cohesion: 0.08
Nodes (60): r(), aa(), ay(), be(), bi(), bt(), bu(), c() (+52 more)

### Community 8 - "drought_map.dart"
Cohesion: 0.04
Nodes (48): _basin, _body, build, c, _card, _cell, _cells, _chip (+40 more)

### Community 9 - "test_role_sweep.py"
Cohesion: 0.13
Nodes (13): Farm, Meta, FarmActivity, Meta, classify(), fingerprint(), iter_routes(), make_client() (+5 more)

### Community 10 - "farm_qa.py"
Cohesion: 0.12
Nodes (34): default_sowing_date(), _next_month_date(), a_crop_status(), a_farm_info(), a_fertilizer(), a_how_calculated(), a_last_watering(), a_next_watering() (+26 more)

### Community 11 - "prediction_views.py"
Cohesion: 0.05
Nodes (25): SoilProbeReading, Meta, suggestions(), sync_if_stale(), assistant_chat_api(), assistant_page_view(), crop_recommendation_api(), drought_prediction_api() (+17 more)

### Community 12 - "Agricultural Metrics Dashboard - Quick Start Guide"
Cohesion: 0.05
Nodes (42): 1. Install Dependencies, 1. **Soil Metrics** 🌍, 2. Apply Database Migrations, 2. **Climate Metrics** ☀️, 3. Create Admin User, 3. **Drought Indices** 💧, 4. **Agricultural Metrics** 🌱, 4. Run Development Server (+34 more)

### Community 14 - "map_tiles.py"
Cohesion: 0.10
Nodes (10): _build_providers(), _configured_provider(), _disk_path(), _disk_read(), _disk_write(), _fetch_tile(), map_tile_proxy(), _placeholder_tile() (+2 more)

### Community 15 - "Data Ingestion Implementation Guide"
Cohesion: 0.05
Nodes (39): 1. **Soil Metrics**, 2. **Climate Metrics**, 3. **Drought Indices**, 4. **Agricultural Metrics**, 5. **Remote Sensing Metrics**, 6. **Hydrology Metrics**, 📈 Best Practices, "Column not found" (+31 more)

### Community 16 - "historical_observations_api"
Cohesion: 0.20
Nodes (3): HistoricalObservationsApiTests, NoFabricatedDataTests, historical_observations_api()

### Community 17 - "Agricultural Metrics Dashboard - Implementation Guide"
Cohesion: 0.05
Nodes (36): 1. Soil Metrics 🌍, 2. Climate Metrics ☀️, 3. Drought Indices 💧, 4. Agricultural Metrics 🌱, 5. Remote Sensing Metrics 🛰️, 6. Hydrology Metrics 💧, Add Metrics, Agricultural Metrics Dashboard - Implementation Guide (+28 more)

### Community 18 - "weather_fallback.py"
Cohesion: 0.13
Nodes (10): daily_water(), extraterrestrial_radiation(), met_norway_days(), met_norway_forecast(), penman_monteith_et0(), power_days(), _svp(), symbol_to_wmo() (+2 more)

### Community 19 - "Database Setup Guide"
Cohesion: 0.06
Nodes (35): 1. Create Database, 1. Create Indexes, 2. Create Database User, 2. Enable Query Logging, 3. Configure Django Settings, 4. Install Required Python Packages, Additional Resources, Backup and Restore (+27 more)

### Community 20 - "o"
Cohesion: 0.10
Nodes (34): Ar(), b(), d(), M(), N(), P(), de(), Dr() (+26 more)

### Community 21 - "============================================================================"
Cohesion: 0.06
Nodes (34): ============================================================================, 1. **database_schema_timescaledb.sql** (700+ lines), 2. **settings_production.py** (250+ lines), 3. **pgbouncer.ini** (180+ lines), ============================================================================, 4. **pgbouncer_userlist.txt**, 5. **pgbackrest.conf** (250+ lines), 6. **.env.production** (+26 more)

### Community 22 - "============================================================================"
Cohesion: 0.06
Nodes (33): ============================================================================, 10. **DATABASE_IMPLEMENTATION_SUMMARY.md** (500 lines), 1. **database_schema_timescaledb.sql** (700 lines), 2. **settings_production.py** (250 lines), 3. **pgbouncer.ini** (180 lines), ============================================================================, 4. **pgbouncer_userlist.txt**, 5. **pgbackrest.conf** (250 lines) (+25 more)

### Community 23 - "2. QUERY EXAMPLES & ANALYTICS"
Cohesion: 0.06
Nodes (33): ============================================================================, 1.1 Database Health Check, 1.2 Manual Backup, 1.3 Refresh Materialized Views, 1. DAILY OPERATIONS, 2.1 Historical Drought Analysis, 2.2 Water Balance by Region, 2.3 Crop Performance Comparison (+25 more)

### Community 24 - "Region"
Cohesion: 0.06
Nodes (42): create_reference_data(), DataImporter, RiskSimulationForm, Command, Command, Command, AgriculturalMetrics, Meta (+34 more)

### Community 25 - "jd"
Cohesion: 0.09
Nodes (22): bd(), cd(), dd(), Ed(), s(), fd(), gd(), hd() (+14 more)

### Community 26 - "============================================================================"
Cohesion: 0.07
Nodes (29): ============================================================================, 1. Create Django Models, 1. Find Failed Login Attempts (Security), 1. LOGIN_ATTEMPTS (Compliance & Security), 2. Create Custom Authentication Backend, 2. User Activity Timeline, 2. USER_SESSIONS (Session Management), 3. Activity Logging Middleware (+21 more)

### Community 27 - "format.dart"
Cohesion: 0.07
Nodes (25): build, _busy, createState, dispose, LoginScreen, _LoginScreenState, onSignedIn, _pass (+17 more)

### Community 28 - "2. Platform Navigation and Main Pages"
Cohesion: 0.07
Nodes (27): 1. Platform Overview and Mission, 2.10 AgroAI Assistant (`/assistant/` & Floating Widget), 2.11 User Accounts & Admin Panel (`/login/`, `/admin-panel/`), 2.1 Landing Page (`/`), 2.2 Interactive Drought Dashboard (`/dashboard/`), 2.3 Prediction & Climate Forecasting Engine (`/analysis/spei-outlook/`), 2.4 Adaptive Planting Window Calendar (`/calendar/`), 2.5 Calculations & Scientific Formulas (`/analysis/calculations/`) (+19 more)

### Community 29 - "history_series.py"
Cohesion: 0.14
Nodes (5): _probe_points(), series(), _source_for(), _sources(), HistorySeriesTests

### Community 30 - "Implementation Summary - Agricultural Metrics Dashboard"
Cohesion: 0.07
Nodes (26): 1. Database Models (7 new models), 2. Forms (7 comprehensive forms), 3. Views (23 new views), 4. Templates (5 new templates), 5. URL Routing, 6. Navigation & Navbar, 7. Dependencies, 8. Settings Configuration (+18 more)

### Community 32 - "seed_render_data.py"
Cohesion: 0.05
Nodes (16): create_default_superuser(), DashboardConfig, seed_reference_data(), UserCreateForm, Meta, Command, Command, _marker_get() (+8 more)

### Community 33 - "math"
Cohesion: 0.16
Nodes (13): boxes(), test_apply_fields_never_raises(), test_cdi_classify_total(), test_clean_polygon_rejects_garbage_cleanly(), test_compass_is_periodic_and_valid(), test_fao56_et0_finite_and_non_negative(), test_field_capacity_above_wilting_point(), test_haversine_symmetric_and_bounded() (+5 more)

### Community 34 - "django_db"
Cohesion: 0.03
Nodes (33): Migration, Migration, Migration, Migration, Migration, Migration, Migration, Migration (+25 more)

### Community 35 - "============================================================================"
Cohesion: 0.08
Nodes (24): ============================================================================, ============================================================================, ABCDryBASiN Database Quick Reference Card, ADDITIONAL RESOURCES, Backup Failed, Backup Operations, Connect to Database, CRITICAL INFORMATION (+16 more)

### Community 36 - "leaflet.js"
Cohesion: 0.09
Nodes (6): a(), Ci(), He(), Ki(), l(), x()

### Community 37 - "3. Category details"
Cohesion: 0.04
Nodes (22): DataIngestionError, 1. Summary, 2. Fixes made, 3.10 Code quality (PMD 7 + CPD, lizard, coverage, ruff), 3.11 Compatibility, 3.12 Portability, 3.1 Unit (pytest, Hypothesis, flutter_test), 3.2 Integration (pytest, PostgreSQL, psycopg) (+14 more)

### Community 39 - "a"
Cohesion: 0.15
Nodes (21): a(), as(), bn(), Br(), en(), es(), gs(), Ko() (+13 more)

### Community 40 - "soil_water_chart.dart"
Cohesion: 0.04
Nodes (49): _Align, build, createState, current, _figure, _indexAt, _kNeed, _kRain (+41 more)

### Community 41 - "assistant_nlu.py"
Cohesion: 0.10
Nodes (17): classify_intent(), _is_symptom_question(), conversation_state(), history_mentions_region(), is_followup(), keyword_score(), _keyword_table(), match_crop() (+9 more)

### Community 42 - "farms_api"
Cohesion: 0.14
Nodes (9): schedule_soil_lookup(), serialize_farm(), _apply_fields(), _decimal_or_none(), farm_detail_api(), farms_api(), _parse_activity(), test_activity_correction_keeps_stored_decimal_amount() (+1 more)

### Community 43 - "fx.dart"
Cohesion: 0.07
Nodes (28): _PasswordField, _PasswordFieldState, _a, build, _c, child, createState, _delay (+20 more)

### Community 44 - "context_processors.py"
Cohesion: 0.27
Nodes (3): _country_options(), _default_region(), navbar()

### Community 45 - "spei_outlook_weather.js"
Cohesion: 0.28
Nodes (18): buildDailyStrip(), buildPrecipChart(), buildPrecipTable(), buildTempChart(), buildTempHeatmap(), clearWeatherViews(), fmt(), hasValues() (+10 more)

### Community 46 - "farm_map.dart"
Cohesion: 0.06
Nodes (28): _basin, c, _cdi, _cdiOn, _centre, createState, farm, _farmFit (+20 more)

### Community 47 - "boundary_screen.dart"
Cohesion: 0.04
Nodes (41): Basin, basinLayers, centre, data, ids, loadBasin, outline, _read (+33 more)

### Community 48 - "je"
Cohesion: 0.25
Nodes (17): je(), a(), b(), c(), d(), E(), f(), g() (+9 more)

### Community 49 - "math"
Cohesion: 0.12
Nodes (12): grid_region(), apply_boundary(), clean_polygon(), farm_advice(), FarmGeometryError, haversine_km(), nearest_region(), polygon_area_centroid() (+4 more)

### Community 50 - "Comprehensive Agronomic & Drought Management Field Guide"
Cohesion: 0.12
Nodes (16): 1.1 Durum Wheat (*Triticum durum*) & Barley (*Hordeum vulgare*), 1.2 Olive Orchards (*Olea europaea*), 1.3 Tomatoes & Open-Field Solanaceous Vegetables (*Solanum lycopersicum*), 1.4 Citrus Orchards (*Citrus sinensis*, *Citrus clementina*), 1. Crop-Specific Irrigation & Phenological Water Demand, 2.1 Available Water Capacity (AWC), 2.2 Irrigation Trigger Thresholds (Management Allowed Depletion - MAD), 2. Soil Physics & Soil Moisture Management (+8 more)

### Community 51 - "Automated Data Gathering Setup Guide"
Cohesion: 0.08
Nodes (24): Automated Data Gathering Setup Guide, Automation Timeline (Daily), "broker connection refused", Check Scheduled Tasks, Configuration, Default Broker (In-Memory, Development Only), Disabling Automation, GEE authentication error during satellite pull (+16 more)

### Community 52 - "farm_tasks.py"
Cohesion: 0.18
Nodes (12): _fertilizer_dates(), _fertilizer_how(), fertilizer_tasks(), _fertilizer_timing(), irrigation_tasks(), _p(), render_text(), value() (+4 more)

### Community 53 - "How the Drought Risk Score Works (Simple Terms)"
Cohesion: 0.12
Nodes (15): 1. Soil moisture risk (0-100), 2. Vegetation stress penalty (0-20), 3. Drought index penalty (0-33), How the Drought Risk Score Works (Simple Terms), One-line summary of every formula, Step 1 — Gather the last 30 days of data, Step 2 — Calculate the derived values, Step 3 — Read today's numbers (+7 more)

### Community 54 - "build_facts"
Cohesion: 0.08
Nodes (12): build_facts(), _daily_rs(), _f(), _level_from_score(), _normalise_level(), _requested_period(), _resolve_region(), _retrieval() (+4 more)

### Community 55 - "numpy"
Cohesion: 0.13
Nodes (9): basin_monthly(), _anomaly(), build(), _rain(), _satellite(), _signal(), signal_rows(), strength() (+1 more)

### Community 56 - "sentinel_tiles.py"
Cohesion: 0.20
Nodes (12): basin_anomalies(), basin_outline(), _build(), day_meta(), drought_detail(), _drought_detail(), _ee(), _latest_day() (+4 more)

### Community 57 - "t"
Cohesion: 0.16
Nodes (11): t(), ae(), s(), ge(), Re(), a(), i(), s() (+3 more)

### Community 58 - "auth_widgets.dart"
Cohesion: 0.04
Nodes (46): action, AuthButton, AuthField, AuthPage, autofill, build, busy, button (+38 more)

### Community 59 - "Automated Data Gathering - QUICK START"
Cohesion: 0.15
Nodes (12): Automated Data Gathering - QUICK START, 📊 Check Task Execution, Linux/Mac, 📝 Logs, 🔍 Monitor (Optional - Flower Dashboard), 🚀 Production Setup (with Redis), ⚡ Start Automation (Right Now), 🎯 Status (+4 more)

### Community 60 - "requests"
Cohesion: 0.20
Nodes (11): fetch_point(), hammer(), _headers(), pg_ctl(), server_process(), start_server(), stop(), test_crash_and_restart() (+3 more)

### Community 61 - "RetrievalIndexTests"
Cohesion: 0.23
Nodes (3): DocumentIndex, _embed_query(), _rag_chunks()

### Community 62 - "rag_config"
Cohesion: 0.22
Nodes (7): build_index(), corpus_signature(), embedding_model_installed(), gather(), get_index(), _index_dir(), rag_config()

### Community 63 - "tests.py"
Cohesion: 0.07
Nodes (16): crop_calendar(), fert_detail(), crop_plan(), tr(), weather_alerts(), _weather_flags(), best_spray_day(), _content() (+8 more)

### Community 64 - "sentinel_tiles.py"
Cohesion: 0.20
Nodes (8): _day_dir(), _day_key(), _drop_old_days(), layer_domain(), _lut(), _s2(), _tile_path(), tile_png()

### Community 65 - "next_actions.dart"
Cohesion: 0.09
Nodes (18): ActionTab, bg, build, createState, farm, _fetch, fg, icon (+10 more)

### Community 66 - "api.dart"
Cohesion: 0.05
Nodes (33): Api, base, _cachePrefix, client, _decode, defaultBase, delete, fields (+25 more)

### Community 67 - "retrieval.py"
Cohesion: 0.29
Nodes (5): data_digests(), _describe(), _digest_cache_key(), _month_label(), _round()

### Community 68 - "assistant_brain.py"
Cohesion: 0.07
Nodes (22): _answer_question(), apply_rules(), _clarify(), _context_lines(), data_signature(), detect_language(), fallback_answer(), _headline() (+14 more)

### Community 69 - "json"
Cohesion: 0.12
Nodes (11): r(), login(), record(), _local_only(), _climate_history(), fixed_in(), get(), main() (+3 more)

### Community 70 - "drought_grid_map.js"
Cohesion: 0.22
Nodes (17): cellValue(), classOf(), colorFor(), driverBars(), initMap(), paint(), renderBasin(), renderCell() (+9 more)

### Community 71 - "services"
Cohesion: 0.10
Nodes (20): databases, databaseName, name, plan, user, fromDatabase, generateValue, key (+12 more)

### Community 72 - "Jt"
Cohesion: 0.18
Nodes (12): Ae(), be(), h(), Ie(), Jt(), ke(), Le(), O() (+4 more)

### Community 73 - "irrigation_calendar.dart"
Cohesion: 0.08
Nodes (23): _body, build, _cell, _choose, createState, _crop, _crops, _cropsCache (+15 more)

### Community 75 - "farm_tasks"
Cohesion: 0.12
Nodes (7): FarmData, farm_tasks(), activity_history(), farm_irrigation(), fetch_daily_water(), recent_activities(), test_weather_outage_is_remembered_briefly()

### Community 76 - "mn"
Cohesion: 0.27
Nodes (11): an(), cn(), hn(), jn(), kn(), ln(), mn(), on() (+3 more)

### Community 77 - "ba"
Cohesion: 0.33
Nodes (11): ba(), da(), ea(), ga(), ia(), ma(), sa(), ta() (+3 more)

### Community 78 - "._fetch"
Cohesion: 0.08
Nodes (13): _c(), Command, _month_list(), _row(), _save(), GridCellClimate, Meta, fetch_cell_months() (+5 more)

### Community 79 - "Command"
Cohesion: 0.23
Nodes (5): Command, monthly_mean(), _month_starts(), start(), _soil_worker()

### Community 81 - "_scope_notes"
Cohesion: 0.23
Nodes (3): _scope_notes(), _unknown_place(), AssistantScopeNoteTests

### Community 82 - "PHASE 2: DATABASE CREATION & CONFIGURATION"
Cohesion: 0.20
Nodes (10): 2.1 Create PostgreSQL Database & User, 2.2 Apply TimescaleDB Schema, 2.3 Enable Required PostgreSQL Extensions, 2.4 Configure PostgreSQL Performance, 2.5 Migrate Data from SQLite to PostgreSQL, 2.6 Verify Data Migration, Option A: Django dumpdata/loaddata (Simpler, for small datasets), Option B: Direct SQL Migration (Better for large datasets) (+2 more)

### Community 84 - "tasks.py"
Cohesion: 0.19
Nodes (7): prewarm_answers(), monthly_spei_forecast(), refresh_drought_grid(), refresh_materialized_views(), sync_smartfarm_probe(), 8. Operations, Provisional rain for the newest months

### Community 85 - "e"
Cohesion: 0.27
Nodes (10): c(), e(), hi(), m(), q(), Qe(), ve(), xe() (+2 more)

### Community 86 - "p"
Cohesion: 0.22
Nodes (10): De(), ei(), ii(), Je(), ni(), oi(), p(), pe() (+2 more)

### Community 87 - "farm_activities_api"
Cohesion: 0.25
Nodes (5): serialize_activity(), farm_activities_api(), farm_activity_detail_api(), _sync_farm(), _sync_last_irrigation()

### Community 88 - "drought_components"
Cohesion: 0.20
Nodes (5): _drought_class(), drought_components(), _past(), _rank_p(), _zscore()

### Community 89 - "TABLE OF CONTENTS"
Cohesion: 0.22
Nodes (8): 10. END-TO-END PREDICTION FLOW, 1. SYSTEM OVERVIEW, 9. THE LLM EXPLAINER, Agricultural Drought Risk Monitoring & Prediction System, Analysis Dashboard: The 6 Real-Time Metric Widgets, APWRS — Deep Analysis Document, TABLE OF CONTENTS, Why 6 Metric Categories?

### Community 90 - "11. APPENDIX: FORMULA REFERENCE"
Cohesion: 0.22
Nodes (9): 11. APPENDIX: FORMULA REFERENCE, Crop Evapotranspiration, Daily Water Balance, Heuristic Drought Risk (Fallback), LSTM Risk Conversion, Penman-Monteith (FAO-56, Allen et al. 1998), Saxton & Rawls (2006) Pedotransfer Functions, Standardized Precipitation Index (SPI) (+1 more)

### Community 91 - "2. METRIC GROUP 1: SOIL METRICS"
Cohesion: 0.22
Nodes (9): 2.1 moisture_content_percent, 2.2 sand_ratio, clay_ratio, silt_ratio, 2.3 root_zone_depth_mm, 2.4 organic_matter_percent, 2.5 infiltration_rate_mmhr, 2.6 field_capacity_percent & wilting_point_percent, 2.7 salinity_ece_dsm, 2.8 ph_level (+1 more)

### Community 92 - "F"
Cohesion: 0.28
Nodes (9): F(), G(), j(), k(), me(), Oe(), s(), Se() (+1 more)

### Community 93 - "prediction_views.py"
Cohesion: 0.13
Nodes (10): build_sections(), _compare(), _daily_series(), _mean(), relative_series(), _shift_year(), Spec, _window_sum() (+2 more)

### Community 94 - "grid_risk.py"
Cohesion: 0.06
Nodes (20): _score_from_spei(), assess(), basin_drivers(), cell_headline(), headline_view(), insight_text(), _iso(), _lead() (+12 more)

### Community 95 - "CombinedDroughtIndicatorTests"
Cohesion: 0.15
Nodes (5): build(), classify(), farm_status(), nearest_cell(), CombinedDroughtIndicatorTests

### Community 97 - "3. METRIC GROUP 2: CLIMATE METRICS"
Cohesion: 0.25
Nodes (8): 3.1 rainfall_mm, 3.2 seasonal_rainfall_variability, 3.3 temperature_max_c, temperature_min_c, temperature_mean_c, 3.4 relative_humidity_percent, 3.5 wind_speed_ms, 3.6 solar_radiation_mjm2day, 3.7 evapotranspiration_et0_mmday & evapotranspiration_etc_mmday, 3. METRIC GROUP 2: CLIMATE METRICS

### Community 98 - "6. METRIC GROUP 5: REMOTE SENSING METRICS"
Cohesion: 0.25
Nodes (8): 6.1 ndvi (Normalized Difference Vegetation Index), 6.2 ndwi (Normalized Difference Water Index), 6.3 land_surface_temperature_c (LST), 6.4 satellite_soil_moisture_percent, 6.5 satellite_source, 6.6 vegetation_condition_index (VCI), 6.7 evapotranspiration_sebal_mmday, 6. METRIC GROUP 5: REMOTE SENSING METRICS

### Community 99 - "============================================================================"
Cohesion: 0.25
Nodes (8): ============================================================================, Connection Issues, MAINTENANCE SCHEDULE, Performance Problems, ROLLBACK PROCEDURE, SUPPORT & REFERENCES, TimescaleDB Issues, TROUBLESHOOTING

### Community 100 - "calculate_wilting_point"
Cohesion: 0.21
Nodes (5): calculate_available_water_capacity(), calculate_field_capacity(), calculate_wilting_point(), _saxton_rawls_inputs(), Correctness

### Community 101 - "test_assistant_brain.py"
Cohesion: 0.29
Nodes (3): allowed_numbers(), _collect_numbers(), validate_numbers()

### Community 102 - "cell_drought"
Cohesion: 0.29
Nodes (3): status(), basin_sections(), cell_drought()

### Community 103 - "7. METRIC GROUP 6: HYDROLOGY METRICS"
Cohesion: 0.29
Nodes (7): 7.1 precipitation_mm & evapotranspiration_mm, 7.2 groundwater_depth_m, 7.3 runoff_mm & river_flow_m3s, 7.4 reservoir_storage_m3 & irrigation_supply_available_m3, 7.5 soil_water_deficit_index_mm, 7.6 water_balance_percent, 7. METRIC GROUP 6: HYDROLOGY METRICS

### Community 104 - "8. HOW AI PREDICTS DROUGHT"
Cohesion: 0.29
Nodes (7): 8.1 The Three-Layer Prediction Architecture, 8.2 XGBoost — The Risk Scorer, 8.3 LSTM — The Soil Moisture Forecaster, 8.4 Heuristic (Physics-Based) Fallback, 8.5 The Penman-Monteith ET0 Engine, 8.6 The Daily Water Balance, 8. HOW AI PREDICTS DROUGHT

### Community 105 - "1.1 Environment Setup"
Cohesion: 0.29
Nodes (7): 1.1 Environment Setup, 1.2 Backup Current SQLite Database, 1.3 Install Python Dependencies, Linux (Production - Ubuntu/Debian), macOS (Intel/Apple Silicon), PHASE 1: PRE-MIGRATION PREPARATION, Windows (Development)

### Community 106 - "chat_completion"
Cohesion: 0.14
Nodes (10): api_configured(), _chat_api(), chat_completion(), _chat_ollama(), _facts_for_prompt(), installed_models(), llm_answer(), llm_config() (+2 more)

### Community 108 - "app_test.dart"
Cohesion: 0.04
Nodes (21): ApiException, _boot, build, createState, _FarmerAppState, _firstFarms, initState, _loaded (+13 more)

### Community 110 - "0025_dedupe_speiforecasts.py"
Cohesion: 0.33
Nodes (3): dedupe_speiforecasts(), Migration, noop_reverse()

### Community 112 - "chat_tab.dart"
Cohesion: 0.07
Nodes (27): _bubble, build, _busy, _byFarm, _c, ChatTab, _ChatTabState, _Conversation (+19 more)

### Community 113 - "5. METRIC GROUP 4: AGRICULTURAL METRICS"
Cohesion: 0.33
Nodes (6): 5.1 growth_stage & crop_coefficient_kc, 5.2 crop_water_requirement_mmday (CWR), 5.3 yield_reduction_factor, 5.4 irrigation_method, irrigation_efficiency_percent, water_applied_mm, 5.5 leaf_temperature_c & stomatal_conductance, 5. METRIC GROUP 4: AGRICULTURAL METRICS

### Community 114 - "============================================================================"
Cohesion: 0.33
Nodes (6): ============================================================================, ============================================================================, Migration Guide: SQLite → PostgreSQL + TimescaleDB + PostGIS, PostGIS for geospatial data, and PgBouncer for connection pooling., PostgreSQL 14+ database with TimescaleDB for time-series optimization,, This guide covers the complete migration from SQLite to a production-grade

### Community 115 - "PHASE 3: CONNECTION POOLING SETUP"
Cohesion: 0.33
Nodes (6): 3.1 Install and Configure PgBouncer, 3.2 Configure Django to Use PgBouncer, 3.3 Test PgBouncer Connection, Linux:, macOS:, PHASE 3: CONNECTION POOLING SETUP

### Community 116 - "legend"
Cohesion: 0.33
Nodes (3): legend(), s2_legend_api(), s2_value_api()

### Community 117 - "d"
Cohesion: 0.33
Nodes (6): at(), d(), ht(), Li(), v(), W()

### Community 118 - "oi"
Cohesion: 0.18
Nodes (14): S(), hi(), Jo(), jr(), li(), nt(), oi(), B() (+6 more)

### Community 120 - "4. METRIC GROUP 3: DROUGHT INDICES"
Cohesion: 0.40
Nodes (5): 4.1 spi_1month, spi_3month, spi_12month, 4.2 spei_1month, spei_3month, spei_12month, 4.3 pdsi_value, 4.4 drought_severity_class, 4. METRIC GROUP 3: DROUGHT INDICES

### Community 121 - "PHASE 4: BACKUP & RECOVERY SETUP"
Cohesion: 0.40
Nodes (5): 4.1 Install and Configure pgBackRest, 4.2 Create Backup Schedule (Crontab), 4.3 Test Backup & Recovery, Linux:, PHASE 4: BACKUP & RECOVERY SETUP

### Community 122 - "PHASE 5: DJANGO CONFIGURATION"
Cohesion: 0.40
Nodes (5): 5.1 Update Django Settings, 5.2 Create .env File, 5.3 Run Django Migrations, 5.4 Test Application, PHASE 5: DJANGO CONFIGURATION

### Community 123 - "PHASE 6: PERFORMANCE OPTIMIZATION"
Cohesion: 0.40
Nodes (5): 6.1 Create Indexes, 6.2 Analyze Database Statistics, 6.3 Monitor Slow Queries, 6.4 Setup Query Monitoring, PHASE 6: PERFORMANCE OPTIMIZATION

### Community 124 - "CURSORAGRI"
Cohesion: 0.33
Nodes (5): Common commands, CURSORAGRI, Guidelines, Hosting on a Windows PC, Project layout

### Community 125 - "numpy"
Cohesion: 0.11
Nodes (8): Command, _boot_gap(), Command, correct(), crps_ens(), crps_norm01(), fit_maps(), _gamma_mom()

### Community 126 - "FarmerSignupForm"
Cohesion: 0.20
Nodes (3): FarmerSignupForm, _json_body(), mobile_signup_api()

### Community 127 - "geo.dart"
Cohesion: 0.11
Nodes (16): a, areaHa, boundaryProblem, earthRadiusM, fromGeoJson, ha, lat0, maxAreaHa (+8 more)

### Community 128 - "crop_tab.dart"
Cohesion: 0.06
Nodes (34): _advice, _application, _bestCrops, build, c, classBadge, colors, createState (+26 more)

### Community 129 - "agri_dashboard/urls.py"
Cohesion: 0.06
Nodes (9): ApiTokenMiddleware, FarmerScopeMiddleware, HeadNoBodyMiddleware, LoginRequiredMiddleware, NoCacheHTMLMiddleware, not_found(), server_failed(), HeadNoBodyTests (+1 more)

### Community 130 - "g"
Cohesion: 0.26
Nodes (12): Ad(), a(), b(), i(), o(), s(), u(), w() (+4 more)

### Community 132 - "rt"
Cohesion: 0.25
Nodes (9): ci(), fn(), ii(), ni(), Pi(), g(), rt(), Si() (+1 more)

### Community 133 - "PHASE 7: VERIFICATION & TESTING"
Cohesion: 0.50
Nodes (4): 7.1 Migration Verification Checklist, 7.2 Performance Testing, 7.3 Disaster Recovery Drill, PHASE 7: VERIFICATION & TESTING

### Community 134 - "PHASE 8: CUTOVER & GO-LIVE"
Cohesion: 0.50
Nodes (4): 8.1 Pre-Cutover Checklist, 8.2 Cutover Steps, 8.3 Post-Cutover Monitoring, PHASE 8: CUTOVER & GO-LIVE

### Community 135 - "SmartFarmParsingTests"
Cohesion: 0.18
Nodes (6): _fake_jwt(), _sf_env(), _sf_row(), SmartFarmParsingTests, fake_get(), fake_get()

### Community 136 - "region_water.py"
Cohesion: 0.24
Nodes (4): balance(), _centre(), _weather(), RegionWaterBalanceTests

### Community 137 - "retrieval.py"
Cohesion: 0.25
Nodes (4): _crop_kb_chunks(), _docs_dir(), load_corpus(), _markdown_chunks()

### Community 138 - "bi"
Cohesion: 0.50
Nodes (4): bi(), Pi(), Ti(), u()

### Community 139 - "cdi.dart"
Cohesion: 0.09
Nodes (19): build, _cdi, _cdiAt, cdiColors, CdiFarmChip, cdiFill, cdiForFarm, cdiLabel (+11 more)

### Community 140 - "SimpleTestCase"
Cohesion: 0.31
Nodes (3): ensure_soil(), AssistantTranslationTests, FarmSoilLookupTests

### Community 142 - "drought_grid.py"
Cohesion: 0.07
Nodes (25): add_indices(), _add_months(), basin_geojson_path(), _cell_collection(), _class(), design(), _driver_group(), _event_scores() (+17 more)

### Community 152 - "make_app_icons.py"
Cohesion: 0.11
Nodes (16): _drop(), _leaf(), logo(), _quad(), android(), flutter(), ios(), light() (+8 more)

### Community 153 - "run_screens.py"
Cohesion: 0.21
Nodes (5): login(), main(), screens_for(), main(), server_pid()

### Community 155 - "format.dart"
Cohesion: 0.04
Nodes (54): appTheme, build, _day, dayDiff, errorView, f, fmtDate, fmtNum (+46 more)

### Community 160 - "mobile_login_api"
Cohesion: 0.26
Nodes (8): blocked(), failed(), _key(), succeeded(), login_view(), _clean_text(), mobile_login_api(), Security

### Community 161 - "match_threat"
Cohesion: 0.11
Nodes (11): _strip_article(), answer(), _crop_tokens(), match_threat(), hits(), _score(), suggestions(), _table() (+3 more)

### Community 162 - "auth_views.py"
Cohesion: 0.28
Nodes (4): _home_for(), landing_view(), logout_view(), signup_view()

### Community 163 - "widgets.dart"
Cohesion: 0.05
Nodes (33): appLang, keysFor, langNames, _s, supportedLangs, t, text, tr (+25 more)

### Community 165 - "django_db"
Cohesion: 0.14
Nodes (7): test_api_without_login_gets_json_401(), test_app_login_is_throttled_after_repeated_failures(), test_calculations_page_rejects_bad_parameters_without_500(), test_farmer_login_rejects_odd_usernames_cleanly(), test_no_public_default_superuser_password_outside_debug(), test_unmatched_api_url_gets_json_404(), test_web_login_same_message_for_unknown_user_and_throttle()

### Community 168 - "weather_forecast.py"
Cohesion: 0.07
Nodes (17): covers(), normals(), region_climatology(), _climatology(), _condition(), _daily_humidity(), _error_payload(), fetch_region_forecast() (+9 more)

### Community 170 - "answer_question"
Cohesion: 0.12
Nodes (9): answer_question(), _as_id(), _as_text(), _beyond_horizon(), _clean_conversation(), _clean_history(), prewarm_answers(), get_assistant_answer() (+1 more)

### Community 171 - "numpy"
Cohesion: 0.10
Nodes (16): glo_cdf(), glo_fit(), prepare_frame(), grid(), _spei_for_cell(), _svp(), _calc_prob_zero(), calculate_spi() (+8 more)

### Community 172 - "farm_settings_screen.dart"
Cohesion: 0.06
Nodes (32): _area, _body, _borderChanged, _boundary, build, _busy, createState, _crop (+24 more)

### Community 175 - "crop_suitability.py"
Cohesion: 0.10
Nodes (12): annual_kc(), drought_scenario(), effective_rain(), rank_crops(), region_soil(), salinity_factor(), score_crop(), simulate_season() (+4 more)

### Community 176 - "fao56_et0"
Cohesion: 0.10
Nodes (13): calculate_et0(), fao56_et0(), PhysicalHelperTests, 1. Target variable, 2. Data (per cell, monthly, Jan 1981 → last complete CHIRPS month), 3. Model, 4. Verification protocol, 5. How far ahead — and why it stops there (+5 more)

### Community 177 - "home_screen.dart"
Cohesion: 0.06
Nodes (27): _addFarm, _bottomBar, build, createState, farm, _farmChanged, _farmId, _farms (+19 more)

### Community 178 - "dependencies"
Cohesion: 0.06
Nodes (32): dependencies, cupertino_ui, flutter, flutter_localizations, flutter_map, flutter_secure_storage, geolocator, http (+24 more)

### Community 179 - "manifest.json"
Cohesion: 0.18
Nodes (10): background_color, description, display, icons, name, orientation, prefer_related_applications, short_name (+2 more)

### Community 180 - "2. Questions and answers"
Cohesion: 0.14
Nodes (13): 1. Project identity, 2. Questions and answers, 3. Suggested slide outline, 4. Colors and template, APWRS / ABCDry — Presentation Brief, Brand colors (taken from the website and app), Fonts, Part A: The problem (+5 more)

### Community 181 - "TestCase"
Cohesion: 0.13
Nodes (3): AssistantClarificationTests, BackupDbCommandTests, FarmerAppInstallTests

### Community 182 - "benchmark_drought_grid.py"
Cohesion: 0.11
Nodes (12): _boot_msss_gap(), Command, _fit_lstm(), __init__(), _fit_paper_lstm(), __init__(), _lstm_inputs(), _lstm_predict() (+4 more)

### Community 185 - "prepare_frame"
Cohesion: 0.24
Nodes (4): era5_to_chirps(), ProvisionalRainTests, fake_fetch(), run()

### Community 187 - "conftest.py"
Cohesion: 0.25
Nodes (3): artifacts_dir(), seeded(), _needs_cluster()

### Community 191 - "sitecustomize.py"
Cohesion: 0.36
Nodes (5): _guarded_connect(), _guarded_connect_ex(), _guarded_getaddrinfo(), _is_local(), _note()

### Community 192 - "embed_texts"
Cohesion: 0.29
Nodes (3): _embed_batch(), _embed_legacy(), embed_texts()

### Community 193 - "AppDelegate"
Cohesion: 0.12
Nodes (6): Flutter, AppDelegate, SceneDelegate, RunnerTests, Testing, UIKit

### Community 198 - "smartfarm.py"
Cohesion: 0.08
Nodes (20): Command, _access_token(), configured(), credential_problem(), credentials(), _env(), fetch_probe(), _float_or_none() (+12 more)

### Community 206 - "SentinelTileTests"
Cohesion: 0.16
Nodes (6): basin_bounds(), lonlat_to_tile(), tile_in_basin(), value_at(), SentinelTileTests, s2_tile()

### Community 212 - "analysis_options.yaml"
Cohesion: 0.33
Nodes (5): analyzer, exclude, include, linter, rules

### Community 218 - "APWRS Farmer (Flutter)"
Cohesion: 0.50
Nodes (3): APWRS Farmer (Flutter), Running it, What it does

### Community 232 - "farmer_views.py"
Cohesion: 0.12
Nodes (19): farm_weather(), _can_use_farmer_space(), crops_api(), drought_grid_farmer_api(), drought_now_api(), farm_advice_api(), farm_crop_plan_api(), farm_irrigation_api() (+11 more)

### Community 240 - "i"
Cohesion: 0.50
Nodes (5): i(), Mi(), ne(), e(), zi()

### Community 241 - "0010_region_add_missing_fields.py"
Cohesion: 0.47
Nodes (4): add_columns(), drop_columns(), _existing_columns(), Migration

### Community 242 - "RetrievalIndexTests"
Cohesion: 0.15
Nodes (5): context_numbers(), prompt_block(), sources_for(), _split_long(), RetrievalIndexTests

## Knowledge Gaps
- **570 isolated node(s):** `build`, `createState`, `_edit`, `farmId`, `initState` (+565 more)
  These have ≤1 connection - possible missing edges or undocumented components. (Counts symbols only; 2229 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **59 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `Command` connect `Command` to `Region`?**
  _High betweenness centrality (0.021) - this node is a cross-community bridge._
- **Are the 30 inferred relationships involving `Region` (e.g. with `create_reference_data()` and `DataImporter`) actually correct?**
  _`Region` has 30 INFERRED edges - model-reasoned connections that need verification._
- **What connects `build`, `createState`, `_edit` to the rest of the system?**
  _570 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `turf.min.js` be split into smaller, more focused modules?**
  _Cohesion score 0.027982326951399118 - nodes in this community are weakly interconnected._
- **Why does `Region` connect `Region` to `pandas`, `views/__init__.py`, `prediction_views.py`, `Command`, `history_series.py`, `seed_render_data.py`, `weather_forecast.py`, `assistant_nlu.py`, `context_processors.py`, `Command`, `math`, `requests`, `tests.py`, `assistant_brain.py`, `json`, `smartfarm.py`, `download_metric_template`, `Command`, `Command`?**
  _High betweenness centrality (0.018) - this node is a cross-community bridge._
- **Should `water_tab.dart` be split into smaller, more focused modules?**
  _Cohesion score 0.03934426229508197 - nodes in this community are weakly interconnected._
- **Should `irrigation_schedule.py` be split into smaller, more focused modules?**
  _Cohesion score 0.08205128205128205 - nodes in this community are weakly interconnected._