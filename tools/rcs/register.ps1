<#
.SYNOPSIS
Registers the rcs daemon as a per-user logon task (no admin needed).

.DESCRIPTION
Creates or replaces the task named in schedule.psd1. It starts at logon, runs as
the current user only while they're logged on, without elevation and with no
time limit. Each run starts
`uvw run --project tools\rcs --frozen --no-sync pythonw -m rcs_tool daemon` from
the repo root with no console window. The daemon keeps `gmcli sync --follow`
running and logs new texts to the brief; its log is tools\rcs\.state\daemon.log.

Register only after pairing (`rcs pair`, README). With --no-sync a run never
installs anything, so sync the venv first; registering checks that rcs imports
and refuses if it doesn't.

.PARAMETER TaskName
Overrides the task name from schedule.psd1, e.g. to test with a throwaway name.

.PARAMETER RunNow
Starts the task once right after registering it.

.EXAMPLE
.\tools\rcs\register.ps1 -WhatIf
.\tools\rcs\register.ps1 -RunNow
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$TaskName,
    [switch]$RunNow
)
$ErrorActionPreference = 'Stop'

$config = Import-PowerShellDataFile (Join-Path $PSScriptRoot 'schedule.psd1')
if (-not $TaskName) { $TaskName = $config.TaskName }
$toolRoot = $PSScriptRoot
$repoRoot = (Resolve-Path (Join-Path $toolRoot '..\..')).Path
# uvw is uv's windowless build; with pythonw the run opens no console.
$uvw = (Get-Command uvw.exe).Source
# uv (with a console) for the venv check below, whose exit code is needed.
$uv = (Get-Command uv.exe).Source

$action = New-ScheduledTaskAction -Execute $uvw `
    -Argument "run --project `"$toolRoot`" --frozen --no-sync pythonw -m rcs_tool daemon" `
    -WorkingDirectory $repoRoot
$user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
# No time limit (it's always on); IgnoreNew so a second start can't double the sync
# (the daemon's own lock refuses a second copy too).
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount $config.RestartCount `
    -RestartInterval (New-TimeSpan -Minutes $config.RestartIntervalMinutes)

if ($PSCmdlet.ShouldProcess("$($config.TaskPath)$TaskName at logon", 'Register scheduled task')) {
    # Without a synced venv every run fails with no console to show it. -I imports
    # from the venv, not from an rcs_tool folder in the current directory.
    # 'Continue' because Windows PowerShell can turn a native command's stderr into
    # terminating errors.
    $ErrorActionPreference = 'Continue'
    & $uv run --project $toolRoot --frozen --no-sync python -I -c 'import rcs_tool.daemon'
    $isSynced = $LASTEXITCODE -eq 0
    $ErrorActionPreference = 'Stop'
    if (-not $isSynced) {
        throw "The rcs venv isn't synced, so every run would fail. From the repo root, run 'uv sync --project tools/rcs --frozen', then register again."
    }
    Register-ScheduledTask -TaskName $TaskName -TaskPath $config.TaskPath -Action $action `
        -Trigger $trigger -Principal $principal -Settings $settings -Force `
        -Description 'Signal: syncs texts through gmcli and logs new ones to the brief (tools/rcs).' | Out-Null
    Write-Host "Registered '$TaskName': at logon."
    if ($RunNow) {
        Start-ScheduledTask -TaskName $TaskName -TaskPath $config.TaskPath
        Write-Host "Started. Log: $toolRoot\.state\daemon.log"
    }
}
