@echo off
rem Jobs run by the scheduled tasks that setup_host.ps1 creates.
rem   run_job.bat recent             newest soil-probe readings and daily rain and weather
rem   run_job.bat weekly             refresh the satellite rows and the drought forecast
rem   run_job.bat backup "FOLDER"    copy the SQLite database to FOLDER
rem Output is appended to logs\host_jobs.log.

cd /d "%~dp0..\.."
set "PY=%CD%\.venv\Scripts\python.exe"
set "PYTHONIOENCODING=utf-8"
if not exist logs mkdir logs
echo ===== %date% %time% %~1 =====>> logs\host_jobs.log
if /i "%~1"=="recent" goto recent
if /i "%~1"=="weekly" goto weekly
if /i "%~1"=="backup" goto backup
echo Unknown job "%~1">> logs\host_jobs.log
exit /b 2

:recent
"%PY%" manage.py sync_smartfarm --days 3 >> logs\host_jobs.log 2>&1
"%PY%" manage.py sync_daily_climate >> logs\host_jobs.log 2>&1
exit /b %errorlevel%

:weekly
"%PY%" manage.py backfill_rs_monthly >> logs\host_jobs.log 2>&1
rem First week of the month: also re-measure the accuracy scores (slower).
set "VERIFY=--no-verify"
"%PY%" -c "import datetime, sys; sys.exit(datetime.date.today().day > 7)" && set "VERIFY="
"%PY%" manage.py build_drought_grid %VERIFY% >> logs\host_jobs.log 2>&1
exit /b %errorlevel%

:backup
"%PY%" manage.py backup_db --to "%~2" >> logs\host_jobs.log 2>&1
exit /b %errorlevel%
