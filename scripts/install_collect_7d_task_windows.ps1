<#
.SYNOPSIS
Registers the persistent, battery-safe, unlimited-duration Windows Task Scheduler job
\GamaCollect7D running scripts/windows_collect_7d_supervisor.py using the in-repo .venv.
Fixes the 0xC000013A (STATUS_CONTROL_C_EXIT) console-close / StopIfGoingOnBatteries root cause.
#>
[CmdletBinding()]
param(
    [string]$ProjectDir = 'D:\DATA\code\Gama',
    [string]$TaskName = 'GamaCollect7D',
    [int]$Seed = 800001,
    [int]$HeapMiB = 6144,
    [switch]$StartNow
)

$ErrorActionPreference = 'Stop'

$Supervisor = Join-Path $ProjectDir 'scripts\windows_collect_7d_supervisor.py'
if (-not (Test-Path $Supervisor)) {
    throw "Supervisor script not found: $Supervisor"
}

$VenvPythonW = Join-Path $ProjectDir '.venv\Scripts\pythonw.exe'
$VenvPython  = Join-Path $ProjectDir '.venv\Scripts\python.exe'
$RunnerExe = if (Test-Path $VenvPythonW) { $VenvPythonW } elseif (Test-Path $VenvPython) { $VenvPython } else { (Get-Command python -ErrorAction Stop).Source }

$ArgsStr = "-u `"$Supervisor`" --seed $Seed --heap-mib $HeapMiB --modes fixed_station mobile_robot"

$Action = New-ScheduledTaskAction -Execute $RunnerExe -Argument $ArgsStr -WorkingDirectory $ProjectDir
# Manual / on-demand trigger (far future placeholder so Task Scheduler does not spawn duplicate runs)
$Trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddYears(1)
$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit ([TimeSpan]::Zero)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "Persistent GAMA 1.9.3 7-day Collect Training Data Supervisor (fixed_station -> mobile_robot, Native Kernel)." `
    -Force | Out-Null

Write-Output "Registered Task Scheduler job: \$TaskName"
Write-Output "  Executable : $RunnerExe"
Write-Output "  Arguments  : $ArgsStr"
Write-Output "  Battery    : AllowStartIfOnBatteries=True, DontStopIfGoingOnBatteries=True"
Write-Output "  TimeLimit  : Unlimited (PT0S)"

if ($StartNow) {
    Start-ScheduledTask -TaskName $TaskName
    Start-Sleep -Seconds 3
    Write-Output "Started \$TaskName."
}

schtasks /Query /TN $TaskName /FO LIST
