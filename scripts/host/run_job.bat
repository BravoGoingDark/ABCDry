@echo off
rem Jobs run by the scheduled tasks that setup_host.ps1 creates.
rem   run_job.bat weekly             refresh the satellite rows and the drought forecast
rem   run_job.bat backup "FOLDER"    copy the SQLite database to FOLDER
rem Output is appended to logs\host_jobs.log.

cd /d "%~dp0..\.."
set "PY=%CD%\.venv\Scripts\python.exe"
set "PYTHONIOENCODING=utf-8"
if not exist logs mkdir logs
echo ===== %date% %time% %~1 =====>> logs\host_jobs.log
if /i "%~1"=="weekly" goto weekly
if /i "%~1"=="backup" goto backup
echo Unknown job "%~1">> logs\host_jobs.log
exit /b 2

:weekly
"%PY%" manage.py backfill_rs_monthly >> logs\host_jobs.log 2>&1
"%PY%" manage.py build_drought_grid --no-verify >> logs\host_jobs.log 2>&1
exit /b %errorlevel%

:backup
"%PY%" manage.py backup_db --to "%~2" >> logs\host_jobs.log 2>&1
exit /b %errorlevel%
