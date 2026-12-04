<#
.SYNOPSIS
Installs global Windows PowerShell/PATH commands (pushgama, pullgama, statusgama)
and registers the independent Windows Task Scheduler job \GamaAutoSyncWindows.
#>
[CmdletBinding()]
param(
    [string]$ProjectDir = 'D:\DATA\code\Gama',
    [string]$TaskName = 'GamaAutoSyncWindows',
    [int]$IntervalMinutes = 15
)

$ErrorActionPreference = 'Stop'

$SyncScript = Join-Path $ProjectDir 'scripts\gama_github_sync.py'
if (-not (Test-Path $SyncScript)) {
    throw "Sync engine script not found: $SyncScript"
}

$VenvPy = Join-Path $ProjectDir '.venv\Scripts\python.exe'
$PythonExe = if (Test-Path $VenvPy) { $VenvPy } else { (Get-Command python -ErrorAction Stop).Source }
$BinDir = Join-Path $env:LOCALAPPDATA 'GamaSync\bin'
New-Item -ItemType Directory -Path $BinDir -Force | Out-Null

# 1. Create permanent .cmd shims in %LOCALAPPDATA%\GamaSync\bin
$commands = @{
    'pushgama'   = 'push'
    'pullgama'   = 'pull'
    'statusgama' = 'status'
}

foreach ($name in $commands.Keys) {
    $action = $commands[$name]
    $cmdPath = Join-Path $BinDir "$name.cmd"
    $cmdContent = "@echo off`r`n`"$PythonExe`" -u `"$SyncScript`" $action %*`r`nexit /b %ERRORLEVEL%`r`n"
    [System.IO.File]::WriteAllText($cmdPath, $cmdContent, [System.Text.UTF8Encoding]::new($false))
    Write-Output "Installed shim: $cmdPath"
}

# 2. Ensure %LOCALAPPDATA%\GamaSync\bin and GitHub CLI are on User PATH (idempotent)
$currentUserPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if ($null -eq $currentUserPath) { $currentUserPath = '' }
$entries = @($currentUserPath -split ';' | Where-Object { $_.Trim() -ne '' })

$desiredPaths = @($BinDir)
if (Test-Path 'C:\Program Files\GitHub CLI\gh.exe') {
    $desiredPaths += 'C:\Program Files\GitHub CLI'
}

$pathChanged = $false
foreach ($dp in $desiredPaths) {
    $exists = $false
    foreach ($e in $entries) {
        if ($e.TrimEnd('\').Equals($dp.TrimEnd('\'), [System.StringComparison]::OrdinalIgnoreCase)) {
            $exists = $true
            break
        }
    }
    if (-not $exists) {
        $entries += $dp
        $pathChanged = $true
    }
}

if ($pathChanged) {
    $newUserPath = ($entries -join ';')
    [Environment]::SetEnvironmentVariable('Path', $newUserPath, 'User')
    Write-Output "Updated User PATH with: $($desiredPaths -join ', ')"
} else {
    Write-Output "User PATH already contains required entries."
}

# 3. Install idempotent PowerShell 5.1 profile functions (optional if Documents is protected by Controlled Folder Access;
#    PATH shims in %LOCALAPPDATA%\GamaSync\bin already make pushgama/pullgama/statusgama work globally in PowerShell & CMD)
$profilePath = $PROFILE.CurrentUserCurrentHost
if ([string]::IsNullOrWhiteSpace($profilePath)) {
    $profilePath = Join-Path ([Environment]::GetFolderPath('MyDocuments')) 'WindowsPowerShell\Microsoft.PowerShell_profile.ps1'
}
$profileDir = Split-Path -Parent $profilePath
try {
    New-Item -ItemType Directory -Path $profileDir -Force -ErrorAction Stop | Out-Null
    if (Test-Path $profileDir) {
        $markerStart = '# >>> GAMA GITHUB SYNC COMMANDS >>>'
        $markerEnd   = '# <<< GAMA GITHUB SYNC COMMANDS <<<'

        $profileBlock = @"
$markerStart
function pushgama {
    & '$PythonExe' -u '$SyncScript' push @args
}
function pullgama {
    & '$PythonExe' -u '$SyncScript' pull @args
}
function statusgama {
    & '$PythonExe' -u '$SyncScript' status @args
}
$markerEnd
"@

        $existingProfile = if (Test-Path $profilePath) { Get-Content $profilePath -Raw } else { '' }
        if ($null -eq $existingProfile) { $existingProfile = '' }

        $pattern = "(?s)$([regex]::Escape($markerStart)).*?$([regex]::Escape($markerEnd))"
        if ($existingProfile -match $pattern) {
            $updatedProfile = [regex]::Replace($existingProfile, $pattern, $profileBlock)
        } else {
            $sep = if ($existingProfile.Length -gt 0 -and -not $existingProfile.EndsWith("`n")) { "`r`n`r`n" } else { '' }
            $updatedProfile = $existingProfile + $sep + $profileBlock + "`r`n"
        }
        [System.IO.File]::WriteAllText($profilePath, $updatedProfile, [System.Text.UTF8Encoding]::new($false))
        Write-Output "Updated PowerShell profile: $profilePath"
    } else {
        Write-Output "Notice: '$profileDir' is protected (e.g. Controlled Folder Access); global User PATH shims in '$BinDir' provide pushgama/pullgama/statusgama."
    }
} catch {
    Write-Output "Notice: Could not write PowerShell profile ($($_.Exception.Message)); global User PATH shims in '$BinDir' provide pushgama/pullgama/statusgama."
}

# 4. Create auto-publisher runner script and register independent Windows Task Scheduler job
$StateDir = Join-Path $ProjectDir 'outputs\gama_ranr\github_sync'
New-Item -ItemType Directory -Path $StateDir -Force | Out-Null
$RunnerCmd = Join-Path $StateDir 'run_auto_publish.cmd'
$TaskOutLog = Join-Path $StateDir 'task_scheduler.log'
$runnerBody = "@echo off`r`nset PATH=C:\Program Files\GitHub CLI;%LOCALAPPDATA%\GamaSync\bin;%PATH%`r`n`"$PythonExe`" -u `"$SyncScript`" auto-publish >> `"$TaskOutLog`" 2>&1`r`nexit /b %ERRORLEVEL%`r`n"
[System.IO.File]::WriteAllText($RunnerCmd, $runnerBody, [System.Text.UTF8Encoding]::new($false))
Write-Output "Created auto-publish runner: $RunnerCmd"

$actionObj = New-ScheduledTaskAction -Execute 'cmd.exe' -Argument "/c `"$RunnerCmd`"" -WorkingDirectory $ProjectDir
$triggerObj = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Minutes $IntervalMinutes) -RepetitionDuration (New-TimeSpan -Days 3650)
$settingsObj = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $actionObj `
    -Trigger $triggerObj `
    -Settings $settingsObj `
    -Description "Independent GAMA Windows verified dataset auto-publisher to GitHub Releases (branch windows)." `
    -Force | Out-Null

Write-Output "Registered Scheduled Task: \$TaskName (every $IntervalMinutes minutes)"
schtasks /Query /TN $TaskName /FO LIST
