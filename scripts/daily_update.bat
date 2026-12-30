@echo off
rem Daily data update, run by the Windows scheduled task "APWRS daily data update".
rem   1. SmartFarm soil probe: new readings (sync_smartfarm)
rem   2. Daily basin rain and weather for the Historical page (sync_daily_climate)
rem   3. Analysis map: today's NDVI / NDWI / temperature / rainfall / SPI tiles (warm_map_layers)
rem The drought risk is the gridded forecast (build_drought_grid, Celery weekly/monthly).
rem Output is appended to logs\daily_update.log.

cd /d "%~dp0.."
set "PY=C:\Users\Taha\AppData\Local\Programs\Python\Python311\python.exe"
rem On any other PC, use the project's own virtual environment.
if not exist "%PY%" set "PY=%CD%\.venv\Scripts\python.exe"
set "PYTHONIOENCODING=utf-8"
if not exist logs mkdir logs

echo ===== %date% %time% =====>> logs\daily_update.log
"%PY%" manage.py sync_smartfarm --days 14 >> logs\daily_update.log 2>&1
"%PY%" manage.py sync_daily_climate >> logs\daily_update.log 2>&1
"%PY%" manage.py warm_map_layers >> logs\daily_update.log 2>&1
echo.>> logs\daily_update.log
