param(
    [Parameter(Mandatory=$true)][string]$ProjectDirectory,
    [string]$StateDirectory = "$env:LOCALAPPDATA\GamaSync"
)
$ErrorActionPreference = 'Stop'
if (-not $IsWindows -and $PSVersionTable.PSEdition -eq 'Core') { throw 'Run this installer on Windows.' }
$ToolRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$ProjectDirectory = (Resolve-Path $ProjectDirectory).Path
if (-not (Test-Path (Join-Path $ProjectDirectory 'models\main.gaml'))) { throw 'Select the GAMA project root.' }
$Python = (Get-Command python -ErrorAction Stop).Source
Get-Command git, gh -ErrorAction Stop | Out-Null
& $Python -c 'import sys; assert sys.version_info >= (3, 10)'
if ($LASTEXITCODE) { throw 'Python 3.10+ is required.' }
$CanPush = & gh api repos/tinnt-310/Gama --jq '.permissions.push'
if ($LASTEXITCODE -or $CanPush -ne 'true') { throw 'Authenticate with gh auth login using an account with push access first.' }
New-Item -ItemType Directory -Force $StateDirectory | Out-Null
$Config = Join-Path $StateDirectory 'config.json'
@{
    schema=1; machine_id='machine-2'; repository='tinnt-310/Gama'; allow_public_datasets=$true
    project=$ProjectDirectory; state=$StateDirectory; quiet_seconds=120
    source_snapshots=@{}; report_directories=@(); dataset_roots=@((Join-Path $ProjectDirectory 'outputs\gama_ranr\collection'))
} | ConvertTo-Json -Depth 5 | Set-Content -Encoding UTF8 $Config
$Runner = Join-Path $ToolRoot 'scripts\gama_sync.py'
$PythonLiteral = $Python.Replace("'", "''")
$RunnerLiteral = $Runner.Replace("'", "''")
$ConfigLiteral = $Config.Replace("'", "''")
$Bin = Join-Path $StateDirectory 'bin'
New-Item -ItemType Directory -Force $Bin | Out-Null
foreach ($Command in @('pushgama','pullgama','statusgama')) {
    $ActionName = @{pushgama='push';pullgama='pull';statusgama='status'}[$Command]
    $Batch = "@echo off`r`n`"$Python`" -B `"$Runner`" $ActionName --config `"$Config`" %*`r`nexit /b %errorlevel%`r`n"
    [IO.File]::WriteAllText((Join-Path $Bin "$Command.cmd"), $Batch, [Text.Encoding]::Default)
}
$UserPath = [Environment]::GetEnvironmentVariable('Path','User')
if (($UserPath -split ';') -notcontains $Bin) {
    [Environment]::SetEnvironmentVariable('Path', "$Bin;$UserPath", 'User')
}
if (($env:PATH -split ';') -notcontains $Bin) { $env:PATH = "$Bin;$env:PATH" }
$Block = @"
# BEGIN GAMA SYNC
function global:pushgama { & '$PythonLiteral' -B '$RunnerLiteral' push --config '$ConfigLiteral' @args }
function global:pullgama { & '$PythonLiteral' -B '$RunnerLiteral' pull --config '$ConfigLiteral' @args }
function global:statusgama { & '$PythonLiteral' -B '$RunnerLiteral' status --config '$ConfigLiteral' @args }
# END GAMA SYNC
"@
$Documents = [Environment]::GetFolderPath('MyDocuments')
$Profiles = @(
    "$Documents\PowerShell\profile.ps1",
    "$Documents\WindowsPowerShell\profile.ps1",
    $PROFILE.CurrentUserAllHosts
) | Select-Object -Unique
foreach ($Target in $Profiles) {
    New-Item -ItemType Directory -Force (Split-Path $Target) | Out-Null
    $Old = if (Test-Path $Target) { Get-Content -Raw $Target } else { '' }
    if (Test-Path $Target) { Copy-Item $Target "$Target.gama-$(Get-Date -Format yyyyMMddHHmmss).bak" }
    $Old = [regex]::Replace($Old, '(?s)\r?\n?# BEGIN GAMA SYNC.*?# END GAMA SYNC\r?\n?', '')
    ($Old + "`r`n" + $Block + "`r`n") | Set-Content -Encoding UTF8 $Target
}
$Arguments = '-B "{0}" auto --config "{1}"' -f $Runner, $Config
$Action = New-ScheduledTaskAction -Execute $Python -Argument $Arguments -WorkingDirectory $ToolRoot
$Trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(2) -RepetitionInterval (New-TimeSpan -Minutes 2)
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero)
Register-ScheduledTask -TaskName 'GamaPublish-VerifiedCollect' -Action $Action -Trigger $Trigger -Settings $Settings -Description 'Deterministic verified Collect publisher; machine-2 windows' -Force | Out-Null
Invoke-Expression $Block
& $Python -B $Runner configure --config $Config
if ($LASTEXITCODE) { throw 'Source Git metadata configuration requires review; source files were preserved.' }
statusgama
Write-Host 'Installed PowerShell commands and independent Windows scheduled task. Run pushgama for the first Windows publication.'
