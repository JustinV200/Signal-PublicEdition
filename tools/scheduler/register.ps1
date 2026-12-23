<#
.SYNOPSIS
Registers the scheduler daemon as a per-user logon task (no admin needed).

.DESCRIPTION
Creates or replaces the task named 'Signal scheduler daemon'. It starts at logon, runs as
the current user only while they're logged on, without elevation and with no time limit.
Each run starts
`uvw run --project tools\scheduler --frozen --no-sync pythonw -m signal_scheduler daemon`
from the repo root with no console window. The daemon keeps the items, fires them and logs
to tools\scheduler\.state\daemon.log. Its own lock refuses a second copy.

With --no-sync a run never installs anything, so sync the venv first
(`uv sync --project tools/scheduler --frozen`); registering checks that the scheduler
imports and refuses if it doesn't.

.PARAMETER TaskName
Overrides the task name, e.g. to test with a throwaway name.

.PARAMETER RunNow
Starts the task once right after registering it.

.EXAMPLE
.\tools\scheduler\register.ps1 -WhatIf
.\tools\scheduler\register.ps1 -RunNow
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$TaskName = 'Signal scheduler daemon',
    [switch]$RunNow
)
$ErrorActionPreference = 'Stop'

$taskPath = '\'
# Task Scheduler restarts a daemon that died this many times, this many minutes apart.
$restartCount = 3
$restartIntervalMinutes = 1
$toolRoot = $PSScriptRoot
$repoRoot = (Resolve-Path (Join-Path $toolRoot '..\..')).Path
# uvw is uv's windowless build; with pythonw the run opens no console.
$uvw = (Get-Command uvw.exe).Source
# uv (with a console) for the venv check below, whose exit code is needed.
$uv = (Get-Command uv.exe).Source

$action = New-ScheduledTaskAction -Execute $uvw `
    -Argument "run --project `"$toolRoot`" --frozen --no-sync pythonw -m signal_scheduler daemon" `
    -WorkingDirectory $repoRoot
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
# No time limit (it's always on); IgnoreNew so a second start can't double the daemon
# (its own lock refuses a second copy too).
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount $restartCount `
    -RestartInterval (New-TimeSpan -Minutes $restartIntervalMinutes)

if ($PSCmdlet.ShouldProcess("$taskPath$TaskName at logon", 'Register scheduled task')) {
    # Without a synced venv every run fails with no console to show it. -I imports
    # from the venv, not from a signal_scheduler folder in the current directory.
    # 'Continue' because Windows PowerShell can turn a native command's stderr into
    # terminating errors.
    $ErrorActionPreference = 'Continue'
    & $uv run --project $toolRoot --frozen --no-sync python -I -c 'import signal_scheduler.daemon'
    $isSynced = $LASTEXITCODE -eq 0
    $ErrorActionPreference = 'Stop'
    if (-not $isSynced) {
        throw "The scheduler venv isn't synced, so every run would fail. From the repo root, run 'uv sync --project tools/scheduler --frozen', then register again."
    }
    Register-ScheduledTask -TaskName $TaskName -TaskPath $taskPath -Action $action `
        -Trigger $trigger -Principal $principal -Settings $settings -Force `
        -Description 'Signal: fires scheduled items at their time or on their event (tools/scheduler).' | Out-Null
    Write-Host "Registered '$TaskName': at logon."
    if ($RunNow) {
        Start-ScheduledTask -TaskName $TaskName -TaskPath $taskPath
        Write-Host "Started. Log: $toolRoot\.state\daemon.log"
    }
}
