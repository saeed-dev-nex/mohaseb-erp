# Mohaseb Pro - in-app update applier.
#
# Spawned detached by the backend when the superuser approves an
# update inside the app (Settings -> Updates). It gives the HTTP
# response a few seconds to reach the browser, stops the running
# server processes of this install, runs the updater in forced mode
# (the approval already happened), and relaunches the app.
# Everything is logged to logs\update-apply.log.

param([Parameter(Mandatory = $true)][string]$RepoRoot)

$ErrorActionPreference = 'Continue'

$logDir = Join-Path $RepoRoot 'logs'
if (-not (Test-Path -LiteralPath $logDir -PathType Container)) {
    New-Item -ItemType Directory -Path $logDir | Out-Null
}
$logFile = Join-Path $logDir 'update-apply.log'

function Write-Log([string]$Message) {
    $line = '{0} {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Message
    Add-Content -LiteralPath $logFile -Value $line -Encoding UTF8
}

Write-Log 'Approved update application started.'
Start-Sleep -Seconds 4

# Stop this install's server processes: python hosts whose command
# line points at this repo and runs the app (daphne / ASGI / the
# production server script). This helper's own command line matches
# none of those markers, so it cannot stop itself.
$repoPattern = [regex]::Escape($RepoRoot)
$targets = Get-CimInstance Win32_Process | Where-Object {
    $_.CommandLine -and
    ($_.CommandLine -match $repoPattern) -and
    ($_.CommandLine -match 'daphne|core\.asgi|run_production_server|runserver')
}
foreach ($proc in $targets) {
    Write-Log ('Stopping server process PID ' + $proc.ProcessId)
    Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue
}
Start-Sleep -Seconds 2

$updater = Join-Path $RepoRoot 'update_project.ps1'
Write-Log 'Running the updater (forced, already approved in-app).'
& powershell -NoProfile -ExecutionPolicy Bypass -File $updater -Force *>> $logFile
$updaterExit = $LASTEXITCODE
Write-Log ('Updater exit code: ' + $updaterExit)

# Drop the pre-update status cache: it describes the old code and
# would keep announcing this same update after the relaunch.
$statusCache = Join-Path $RepoRoot 'backend\.update_status_cache.json'
if (Test-Path -LiteralPath $statusCache) {
    Remove-Item -LiteralPath $statusCache -Force -ErrorAction SilentlyContinue
}

$stateFile = Join-Path $RepoRoot 'update-state.json'
function Set-UpdateState([string]$State, [string]$Step) {
    try {
        $data = Get-Content -LiteralPath $stateFile -Raw | ConvertFrom-Json
        $data.state = $State
        $data.step = $Step
        $data.at = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
        $json = $data | ConvertTo-Json
        [System.IO.File]::WriteAllText($stateFile, $json, (New-Object System.Text.UTF8Encoding $false))
    } catch {
        Write-Log ('Could not update the state file: ' + $_.Exception.Message)
    }
}

function Start-App {
    $launcher = Join-Path $RepoRoot 'run_production.bat'
    if (Test-Path -LiteralPath $launcher -PathType Leaf) {
        Write-Log 'Relaunching the app.'
        Start-Process -FilePath $launcher -WorkingDirectory $RepoRoot
        return $true
    }
    Write-Log 'run_production.bat not found; start the app manually.'
    return $false
}

function Stop-AppServers {
    $targets = Get-CimInstance Win32_Process | Where-Object {
        $_.CommandLine -and
        ($_.CommandLine -match $repoPattern) -and
        ($_.CommandLine -match 'daphne|core\.asgi|run_production_server|runserver')
    }
    foreach ($proc in $targets) {
        Write-Log ('Stopping server process PID ' + $proc.ProcessId)
        Stop-Process -Id $proc.ProcessId -Force -ErrorAction SilentlyContinue
    }
    Start-Sleep -Seconds 2
}

function Wait-Healthy([int]$Attempts) {
    $port = $env:MOHASEB_PORT
    if (-not $port) { $port = '8000' }
    $url = "http://127.0.0.1:$port/api/setup/status/"
    for ($i = 0; $i -lt $Attempts; $i++) {
        try {
            $response = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 5
            if ($response.StatusCode -eq 200) { return $true }
        } catch {
            # Not up yet (or still starting) — keep waiting.
        }
        Start-Sleep -Seconds 5
    }
    return $false
}

if (-not (Start-App)) {
    Write-Log 'Approved update application finished (manual start required).'
    return
}

# Only a cleanly applied update gets the health-check verdict: the
# updater itself already rolls back build/migration failures, and a
# merge failure leaves the old code running untouched.
if ($updaterExit -eq 0) {
    if (Wait-Healthy 36) {
        Set-UpdateState 'succeeded' 'done'
        Write-Log 'Health check passed; the update is live.'
    } else {
        Write-Log 'Health check FAILED after the update; rolling back.'
        Stop-AppServers
        & powershell -NoProfile -ExecutionPolicy Bypass -File $updater -Rollback *>> $logFile
        Write-Log ('Rollback exit code: ' + $LASTEXITCODE)
        if (Start-App) {
            if (Wait-Healthy 24) {
                Write-Log 'The previous version is back up after rollback.'
            } else {
                Set-UpdateState 'rollback_failed' 'health_check'
                Write-Log 'CRITICAL: the app did not come back after rollback; manual intervention is needed.'
            }
        }
    }
}
Write-Log 'Approved update application finished.'
