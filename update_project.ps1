param([switch]$SkipBuild, [switch]$Force, [switch]$Rollback)

# Mohaseb ERP - release updater.
#
# Applies ONE approved release: the approval flag written by the
# backend (Settings -> Updates) pins the release tag's FULL commit
# SHA, and this script installs exactly that commit — verified as a
# published release (a vX.Y.Z tag whose commit is an ancestor of
# origin/main). Before anything changes, a physical database backup
# is taken (manage.py update_backup); if any step after the merge
# fails, the install rolls back automatically: code reset to the
# pre-update commit, database restored, old build regenerated.
# Progress/outcome is written to update-state.json at every step so
# the app can show the last attempt (the backend surfaces it as
# "last_attempt"). A manual -Force run without a flag updates to the
# newest release tag on the console operator's authority.
#
# -Rollback performs the same rollback for the state file's recorded
# attempt (used by apply_update.ps1 when the post-update health check
# fails). Launchers run this script at every start WITHOUT -Force:
# without an approval flag nothing is pulled.

$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$approvalFlag = Join-Path $projectRoot 'update-approved.flag'
$stateFile = Join-Path $projectRoot 'update-state.json'
$script:stateData = [ordered]@{}

function Invoke-Git([string[]]$Arguments) {
    & git -C $projectRoot @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Git command failed: git $($Arguments -join ' ')" }
}

function Get-GitOutput([string[]]$Arguments) {
    $output = & git -C $projectRoot @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Git command failed: git $($Arguments -join ' ')" }
    return ($output | Out-String).Trim()
}

function Write-UpdateState([string]$State, [string]$Step, [string]$Detail) {
    $script:stateData['state'] = $State
    $script:stateData['step'] = $Step
    $script:stateData['detail'] = $Detail
    $script:stateData['at'] = (Get-Date).ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
    $json = $script:stateData | ConvertTo-Json
    [System.IO.File]::WriteAllText($stateFile, $json, (New-Object System.Text.UTF8Encoding $false))
}

function Read-UpdateState {
    if (-not (Test-Path -LiteralPath $stateFile -PathType Leaf)) { return $null }
    try {
        return Get-Content -LiteralPath $stateFile -Raw | ConvertFrom-Json
    } catch {
        return $null
    }
}

function Get-CurrentVersion {
    $versionFile = Join-Path $projectRoot 'VERSION'
    if (Test-Path -LiteralPath $versionFile -PathType Leaf) {
        return (Get-Content -LiteralPath $versionFile -Raw).Trim()
    }
    return ''
}

function Get-BackendPython {
    $venvPython = Join-Path $projectRoot 'backend\.venv\Scripts\python.exe'
    if (Test-Path -LiteralPath $venvPython -PathType Leaf) { return $venvPython }
    return 'python'
}

function Initialize-DjangoSecretKey {
    # Every manage.py call below needs Django settings to load, and
    # with DJANGO_DEBUG off settings fail fast without
    # DJANGO_SECRET_KEY. The launchers set that key only AFTER running
    # this script, so an updater started from a launcher (or by hand
    # in a fresh shell) used to die at the backup step with
    # "DJANGO_SECRET_KEY must be set" — surfacing misleadingly as
    # KeyError: 'update_backup', because Django cannot load settings
    # to discover the command at all. Load the install's own
    # persistent key (backend\.secret_key, maintained by
    # run_production.bat) when the environment does not already carry
    # one. Never generate a new key here: a fresh key would silently
    # invalidate sessions and the encrypted cloud-backup secrets.
    # Fail closed with a clear message when there is no key at all
    # (e.g. a fresh install that has never been started normally).
    if ($env:DJANGO_SECRET_KEY) { return }
    $secretKeyFile = Join-Path $projectRoot 'backend\.secret_key'
    if (Test-Path -LiteralPath $secretKeyFile -PathType Leaf) {
        $env:DJANGO_SECRET_KEY = (Get-Content -LiteralPath $secretKeyFile -Raw).Trim()
    }
    if (-not $env:DJANGO_SECRET_KEY) {
        throw 'DJANGO_SECRET_KEY is not set and backend\.secret_key was not found; start the app once normally (run_production.bat creates the key file) and then retry the update.'
    }
}

function Invoke-Build {
    $backendSetup = Join-Path $projectRoot 'backend\first_run_setup.bat'
    if (-not (Test-Path -LiteralPath $backendSetup -PathType Leaf)) { throw 'backend\first_run_setup.bat was not found.' }
    & $backendSetup
    if ($LASTEXITCODE -ne 0) { throw 'Backend setup or database migrations failed.' }
    Push-Location (Join-Path $projectRoot 'frontend')
    try {
        & npm ci
        if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
        & npm run build
        if ($LASTEXITCODE -ne 0) { throw 'Frontend production build failed.' }
    } finally {
        Pop-Location
    }
}

function Invoke-Rollback([string]$FromSha, [string]$BackupDir) {
    Write-Output "Rolling back to $FromSha ..."
    Invoke-Git @('reset', '--hard', $FromSha)
    if ($BackupDir) {
        $python = Get-BackendPython
        Push-Location (Join-Path $projectRoot 'backend')
        try {
            & $python manage.py update_restore $BackupDir
            if ($LASTEXITCODE -ne 0) { throw 'Database restore failed.' }
        } finally {
            Pop-Location
        }
    }
    if (-not $SkipBuild) { Invoke-Build }
    Write-Output 'Rollback complete.'
}

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Output '[INFO] Automatic update skipped: Git is not installed. Starting with the local version.'
    exit 0
}
$gitRoot = & git -C $projectRoot rev-parse --show-toplevel 2>$null
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace(($gitRoot | Out-String).Trim())) {
    Write-Output '[INFO] Automatic update skipped: this folder is not a Git checkout (release/archive installs cannot self-update). Starting with the local version.'
    exit 0
}
$gitRootPath = (Resolve-Path -LiteralPath ($gitRoot | Out-String).Trim()).Path
$projectRootPath = (Resolve-Path -LiteralPath $projectRoot).Path
if (-not [string]::Equals($gitRootPath.TrimEnd('\\'), $projectRootPath.TrimEnd('\\'), [System.StringComparison]::OrdinalIgnoreCase)) {
    Write-Output '[INFO] Automatic update skipped: run this script from the Git repository root. Starting with the local version.'
    exit 0
}

# --- Rollback mode (post-update health check failed) ----------------
if ($Rollback) {
    $previous = Read-UpdateState
    if ($null -eq $previous -or -not $previous.from_sha) {
        throw 'No recorded update attempt to roll back.'
    }
    $script:stateData = [ordered]@{
        from_sha = $previous.from_sha; from_version = $previous.from_version
        to_version = $previous.to_version; target_sha = $previous.target_sha
        backup_dir = $previous.backup_dir
    }
    try {
        Initialize-DjangoSecretKey
        Invoke-Rollback $previous.from_sha $previous.backup_dir
        Write-UpdateState 'rolled_back' 'health_check' 'Post-update health check failed; the previous version was restored.'
    } catch {
        Write-UpdateState 'rollback_failed' 'health_check' $_.Exception.Message
        throw
    }
    if (Test-Path -LiteralPath $approvalFlag -PathType Leaf) { Remove-Item -LiteralPath $approvalFlag -Force }
    exit 0
}

$changes = & git -C $projectRoot status --porcelain
if ($LASTEXITCODE -ne 0) { throw 'Could not read the Git working tree.' }
if ($changes) {
    Write-Warning 'Uncommitted local changes were found. Update stopped to avoid overwriting them.'
    Write-Output $changes
    exit 2
}

# Updates are approved inside the app by the superuser (Settings ->
# Updates). A launcher start without the approval flag must NOT pull
# new code: it starts the version that is already installed.
$hasFlag = Test-Path -LiteralPath $approvalFlag -PathType Leaf
if (-not $Force -and -not $hasFlag) {
    Write-Output '[INFO] No approved update pending. Starting the current version.'
    exit 0
}

# The approval flag pins the exact release commit. A corrupt flag or
# a malformed SHA fails CLOSED: nothing is merged and the flag stays.
$targetSha = ''
$releaseTag = ''
$targetVersion = ''
if ($hasFlag) {
    try {
        $flag = Get-Content -LiteralPath $approvalFlag -Raw | ConvertFrom-Json
    } catch {
        throw 'The update approval flag is unreadable; update stopped, nothing was changed.'
    }
    $targetSha = [string]$flag.target_sha
    if ($targetSha -notmatch '^[0-9a-fA-F]{40}$') {
        throw 'The update approval flag does not carry a valid full commit SHA; update stopped, nothing was changed.'
    }
    $releaseTag = [string]$flag.release_tag
    $targetVersion = [string]$flag.latest_version
}

Invoke-Git @('fetch', 'origin', 'main', '--tags')
if ($targetSha) {
    # The approved commit must still exist and really be a release:
    # an ancestor of origin/main.
    & git -C $projectRoot rev-parse --verify "$targetSha^{commit}" 2>$null
    if ($LASTEXITCODE -ne 0) { throw 'The approved update commit no longer exists on the remote; update stopped, nothing was changed.' }
    & git -C $projectRoot merge-base --is-ancestor $targetSha 'origin/main'
    if ($LASTEXITCODE -ne 0) { throw 'The approved update commit is not a release on origin/main; update stopped, nothing was changed.' }
} else {
    # Manual -Force with no flag: the newest vX.Y.Z tag on origin/main.
    $best = $null
    foreach ($line in (& git -C $projectRoot tag --list 'v*')) {
        if ($line -match '^v(\d+)\.(\d+)\.(\d+)$') {
            $version = [version]("$($Matches[1]).$($Matches[2]).$($Matches[3])")
            $candidateSha = Get-GitOutput @('rev-parse', "$line^{commit}")
            & git -C $projectRoot merge-base --is-ancestor $candidateSha 'origin/main'
            if ($LASTEXITCODE -ne 0) { continue }
            if ($null -eq $best -or $version -gt $best.Version) {
                $best = @{ Version = $version; Tag = $line; Sha = $candidateSha }
            }
        }
    }
    if ($null -eq $best) { throw 'No release tag (vX.Y.Z) on origin/main was found; nothing to update to.' }
    $targetSha = $best.Sha
    $releaseTag = $best.Tag
    $targetVersion = $best.Version.ToString()
}

$fromSha = Get-GitOutput @('rev-parse', 'HEAD')
$fromVersion = Get-CurrentVersion
$script:stateData = [ordered]@{
    from_sha = $fromSha; from_version = $fromVersion
    to_version = $targetVersion; target_sha = $targetSha
    release_tag = $releaseTag; backup_dir = ''
}
$counts = (Get-GitOutput @('rev-list', '--left-right', '--count', "HEAD...$targetSha")).Split([char[]]" `t", [System.StringSplitOptions]::RemoveEmptyEntries)
$ahead = [int]$counts[0]
$behind = [int]$counts[1]
if ($behind -eq 0 -and $ahead -eq 0 -and -not $hasFlag) {
    # Manual -Force and already on the newest release: nothing to do.
    # (With an approval flag, HEAD == target instead means a previous
    # attempt merged but its build failed — fall through and retry
    # the build steps.)
    Write-Output 'This system is already on the newest release.'
    exit 0
}

# --- Pre-update backup (the update does not start without one) -----
Write-UpdateState 'applying' 'backup' ''
Initialize-DjangoSecretKey
$python = Get-BackendPython
Push-Location (Join-Path $projectRoot 'backend')
try {
    $backupOutput = & $python manage.py update_backup
    if ($LASTEXITCODE -ne 0) { throw 'The pre-update database backup failed.' }
} catch {
    Write-UpdateState 'failed' 'backup' $_.Exception.Message
    throw
} finally {
    Pop-Location
}
$backupDir = ($backupOutput | Where-Object { $_ -and $_.Trim() } | Select-Object -Last 1).Trim()
if (-not (Test-Path -LiteralPath $backupDir -PathType Container)) {
    Write-UpdateState 'failed' 'backup' 'The backup command did not produce a backup directory.'
    throw 'The pre-update backup did not produce a backup directory; update stopped.'
}
$script:stateData['backup_dir'] = $backupDir
Write-Output "Pre-update backup: $backupDir"

# --- Merge the pinned release commit --------------------------------
try {
    if ($behind -gt 0) {
        Write-UpdateState 'applying' 'merge' ''
        if ($ahead -gt 0) {
            Write-Output 'The local branch has commits; merging the approved release safely.'
            & git -C $projectRoot merge --no-edit $targetSha
            if ($LASTEXITCODE -ne 0) {
                & git -C $projectRoot merge --abort
                throw 'Merging the approved release conflicted; the merge was aborted and nothing else changed.'
            }
        } else {
            Invoke-Git @('merge', '--ff-only', $targetSha)
        }
        Write-Output "Project code updated to release $releaseTag."
    }
    if (-not $SkipBuild) {
        Write-UpdateState 'applying' 'build' ''
        Invoke-Build
    }
} catch {
    $failure = $_.Exception.Message
    if ((Get-GitOutput @('rev-parse', 'HEAD')) -ne $fromSha) {
        # Code already moved: roll code + database back, rebuild the
        # old version, and consume the flag — re-approval is a fresh
        # decision the admin makes after seeing the failure.
        try {
            Invoke-Rollback $fromSha $backupDir
            Write-UpdateState 'rolled_back' 'build' $failure
        } catch {
            Write-UpdateState 'rollback_failed' 'build' ($failure + ' | rollback: ' + $_.Exception.Message)
        }
        if (Test-Path -LiteralPath $approvalFlag -PathType Leaf) { Remove-Item -LiteralPath $approvalFlag -Force }
    } else {
        Write-UpdateState 'failed' 'merge' $failure
    }
    throw
}

Write-UpdateState 'applied' 'health_check' ''
Write-Output 'Dependencies, migrations, and the production build are ready.'

# The approved update is fully applied; consume the approval flag so
# later starts do not re-apply it. (On failure above, the script has
# already thrown; the flag stays unless a rollback consumed it.)
if (Test-Path -LiteralPath $approvalFlag -PathType Leaf) { Remove-Item -LiteralPath $approvalFlag -Force }
