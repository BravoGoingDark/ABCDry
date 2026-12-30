<#
Sets up a Windows PC to host APWRS. Run once, in PowerShell as administrator:

  powershell -ExecutionPolicy Bypass -File scripts\host\setup_host.ps1 -Domain my-name.ngrok-free.dev

Creates these scheduled tasks (safe to run again: they are replaced):
  APWRS platform   the website on 127.0.0.1:8000, at startup, restarted if it stops
  APWRS ngrok      the public link, at startup, restarted if it stops (only with -Domain)
  APWRS recent     newest probe readings, daily rain and weather, every 3 hours
  APWRS daily      soil probe and map layers, 05:00
  APWRS weekly     drought forecast, Monday 06:00
  APWRS backup     database copy, 02:00

They run as the current user without administrator rights, even when nobody is
logged in. -DryRun shows what would be created and changes nothing.
#>
param(
    [string]$Domain = '',
    [string]$NgrokExe = 'C:\ngrok\ngrok.exe',
    [string]$BackupDir = 'C:\apwrs-backups',
    [switch]$DryRun
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$python = Join-Path $root '.venv\Scripts\python.exe'
$ngrokConfig = Join-Path $env:LOCALAPPDATA 'ngrok\ngrok.yml'
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$Domain = $Domain -replace '^https?://', '' -replace '/.*$', ''

if (-not $DryRun) {
    $me = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    if (-not $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Open PowerShell as administrator, then run this again.' }
    if (-not (Test-Path $python)) { throw "Not found: $python" }
    if (-not (Test-Path (Join-Path $root '.env'))) { throw "Not found: $root\.env" }
    if ($Domain -and -not (Test-Path $NgrokExe)) { throw "Not found: $NgrokExe" }
    if ($Domain -and -not (Test-Path $ngrokConfig)) { throw "Not found: $ngrokConfig (run: ngrok config add-authtoken ...)" }
}

$atStartup = New-ScheduledTaskTrigger -AtStartup
# Every 5 minutes: does nothing while the program runs, starts it again if it stopped.
$keepAlive = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 5)
$common = @{ AllowStartIfOnBatteries = $true; DontStopIfGoingOnBatteries = $true; StartWhenAvailable = $true; MultipleInstances = 'IgnoreNew' }
$service = New-ScheduledTaskSettingsSet @common -ExecutionTimeLimit ([TimeSpan]::Zero)
$job = New-ScheduledTaskSettingsSet @common -ExecutionTimeLimit (New-TimeSpan -Hours 6)
$jobBat = Join-Path $root 'scripts\host\run_job.bat'
$dailyBat = Join-Path $root 'scripts\daily_update.bat'

$tasks = @(
    @{ Name = 'APWRS platform'; Triggers = @($atStartup, $keepAlive); Settings = $service
       Action = New-ScheduledTaskAction -Execute $python -WorkingDirectory $root -Argument '-m waitress --listen=127.0.0.1:8000 --threads=8 agri_dashboard.wsgi:application' }
    @{ Name = 'APWRS daily'; Triggers = @(New-ScheduledTaskTrigger -Daily -At '05:00'); Settings = $job
       Action = New-ScheduledTaskAction -Execute 'cmd.exe' -WorkingDirectory $root -Argument "/c `"`"$dailyBat`"`"" }
    @{ Name = 'APWRS recent'; Triggers = @(New-ScheduledTaskTrigger -Once -At (Get-Date).Date.AddMinutes(30) -RepetitionInterval (New-TimeSpan -Hours 3)); Settings = $job
       Action = New-ScheduledTaskAction -Execute 'cmd.exe' -WorkingDirectory $root -Argument "/c `"`"$jobBat`" recent`"" }
    @{ Name = 'APWRS weekly'; Triggers = @(New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday -At '06:00'); Settings = $job
       Action = New-ScheduledTaskAction -Execute 'cmd.exe' -WorkingDirectory $root -Argument "/c `"`"$jobBat`" weekly`"" }
    @{ Name = 'APWRS backup'; Triggers = @(New-ScheduledTaskTrigger -Daily -At '02:00'); Settings = $job
       Action = New-ScheduledTaskAction -Execute 'cmd.exe' -WorkingDirectory $root -Argument "/c `"`"$jobBat`" backup `"$BackupDir`"`"" }
)
if ($Domain) {
    $tasks += @{ Name = 'APWRS ngrok'; Triggers = @($atStartup, $keepAlive); Settings = $service
       Action = New-ScheduledTaskAction -Execute $NgrokExe -WorkingDirectory $root -Argument "http --url=$Domain 8000 --config `"$ngrokConfig`" --log `"$root\logs\ngrok.log`"" }
}

if ($DryRun) {
    foreach ($t in $tasks) {
        $null = New-ScheduledTask -Action $t.Action -Trigger $t.Triggers -Settings $t.Settings
        "{0}: {1} {2}" -f $t.Name, $t.Action.Execute, $t.Action.Arguments
    }
    return
}

# Stop our own tasks first; anything else still on the port was started by hand.
foreach ($name in 'APWRS platform', 'APWRS ngrok') { if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) { Stop-ScheduledTask -TaskName $name } }
Start-Sleep -Seconds 3
if (Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue) { throw 'The platform is still running in another window. Press Ctrl+C there (or close it), then run this again.' }
if ($Domain -and (Get-Process ngrok -ErrorAction SilentlyContinue)) { throw 'ngrok is still running in another window. Press Ctrl+C there (or close it), then run this again.' }

# The tasks run without administrator rights, so this user must be able to write here.
New-Item -ItemType Directory -Force -Path $BackupDir, (Join-Path $root 'logs') | Out-Null
foreach ($folder in $root, $BackupDir) {
    icacls.exe $folder /grant "${user}:(OI)(CI)M" /T /C /Q | Out-Null
    if ($LASTEXITCODE -ne 0) { Write-Warning "Some permissions could not be set in $folder" }
}

$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType S4U -RunLevel Limited
foreach ($t in $tasks) {
    Register-ScheduledTask -TaskName $t.Name -Action $t.Action -Trigger $t.Triggers -Settings $t.Settings -Principal $principal -Force | Out-Null
    "Created: $($t.Name)"
}
powercfg.exe /change standby-timeout-ac 0
powercfg.exe /change hibernate-timeout-ac 0

Start-ScheduledTask -TaskName 'APWRS platform'
if ($Domain) { Start-ScheduledTask -TaskName 'APWRS ngrok' }
Start-ScheduledTask -TaskName 'APWRS backup'

'Waiting for the platform to start...'
$ok = $false
foreach ($i in 1..45) {
    try { $ok = (Invoke-WebRequest 'http://127.0.0.1:8000/login/' -UseBasicParsing -TimeoutSec 5).StatusCode -eq 200 } catch { }
    if ($ok) { break }
    Start-Sleep -Seconds 2
}
if ($ok) { 'OK: the platform is running.' } else { Write-Warning "The platform did not answer. See $root\logs\django.log" }
if (Get-ChildItem $BackupDir -Filter 'apwrs-*.sqlite3') { "OK: backup saved in $BackupDir" } else { Write-Warning "No backup yet. See $root\logs\host_jobs.log" }
if ($Domain) {
    if (Get-Process ngrok -ErrorAction SilentlyContinue) { "OK: ngrok is running. Link: https://$Domain" } else { Write-Warning "ngrok is not running. See $root\logs\ngrok.log" }
}
Get-NetFirewallProfile | Where-Object { "$($_.Enabled)" -ne 'True' } | ForEach-Object { Write-Warning "The Windows firewall is OFF for the $($_.Name) network. Turn it on in Windows Security." }
