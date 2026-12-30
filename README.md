# CURSORAGRI

This project is a Django-based agricultural risk monitoring and forecasting application.

## Project layout

```text
.
├── agri_dashboard/        # Django project configuration and settings
├── dashboard/             # Main application logic, models, services, views
├── data/                  # Climate, seasonal, and source data assets
├── database/              # SQL schema definitions and database-related files
├── docs/                  # Documentation: guides (QUICKSTART, AUTOMATION_SETUP, …) and reference PDFs
├── scripts/               # Utility scripts grouped by purpose
│   ├── automation/        # Startup and automation helpers
│   ├── etl/               # ETL / data preparation scripts
│   ├── reports/           # Reporting and PDF generation scripts
│   ├── validation/        # Data quality and system validation checks
│   ├── daily_update.bat   # Daily data update (station climate + SmartFarm), for Windows Task Scheduler
│   └── ...
├── tests/                 # Automated test files
├── templates/             # Django HTML templates
├── static/                # Static frontend assets
├── config/                # Runtime configuration files (Postgres, PgBouncer)
├── artifacts/             # Generated outputs (plots, reports, model artifacts)
├── backups/               # Backup files and historical snapshots
├── keys/                  # Service credentials / access files
├── locale/                # Translation files
├── logs/                  # Runtime and application logs
├── models/                # Model metadata / training artifacts
├── manage.py              # Django management entry point
├── requirements.txt       # Python dependencies
├── Dockerfile             # Container definition
├── .env                   # Local environment configuration
├── .env.example           # Template for environment configuration
├── .gitignore             # Git ignore rules
└── render.yaml            # Deployment config
```

## Guidelines

- Keep application code under `agri_dashboard/` and `dashboard/`.
- Put ad hoc or one-off operational scripts under `scripts/` by purpose.
- Keep generated outputs in `artifacts/`, `logs/`, or `backups/` instead of the repo root.
- Keep database schema and migration-related SQL in `database/`.
- Keep deployment and infrastructure config in `config/`.

## Common commands

```bash
python manage.py migrate
python manage.py runserver
python manage.py collectstatic
python manage.py build_drought_grid       # basin climate grid + SPEI scenario forecast (Earth Engine)
python manage.py sync_smartfarm           # new SmartFarm soil-probe readings
python manage.py sync_daily_climate       # daily basin rain and weather for the Historical page
python manage.py warm_map_layers          # prepare today's analysis-map layers (NDVI, NDWI, temperature, rain, SPI)
```

### Hosting on a Windows PC

In PowerShell as administrator, once `.env`, `.venv` and the database are ready:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\host\setup_host.ps1 -Domain my-name.ngrok-free.dev
```

This starts the site and the ngrok link with Windows, and schedules the data updates and a daily database backup. Set `ALLOW_SIGNUP=0` in `.env` to close public registration.
