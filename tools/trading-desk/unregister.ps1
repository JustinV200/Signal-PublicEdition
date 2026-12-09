<#
.SYNOPSIS
Undoes register.ps1: stops and removes the daemon's logon task.

.DESCRIPTION
Ends a running daemon and deletes the task. Open positions stay with Alpaca (stocks keep
their broker-side brackets). It does NOT delete config.toml or .state\ (desk.db, backups,
logs). To delete them by hand:
  - Remove-Item -Recurse tools\trading-desk\.state

.PARAMETER TaskName
Overrides the task name, e.g. to remove a throwaway test task.

.EXAMPLE
.\tools\trading-desk\unregister.ps1 -WhatIf
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$TaskName = 'Signal trading-desk daemon'
)
$ErrorActionPreference = 'Stop'

if ($PSCmdlet.ShouldProcess($TaskName, 'Unregister the trading desk')) {
    $task = Get-ScheduledTask -TaskName $TaskName -TaskPath '\' -ErrorAction SilentlyContinue
    if (-not $task) {
        Write-Host "No scheduled task '$TaskName'."
        return
    }
    Stop-ScheduledTask -TaskName $TaskName -TaskPath '\'
    # Stopping the task kills only uvw.exe; the daemon's pythonw processes outlive it.
    # Only this checkout's daemon: its venv launcher, and the base pythonw it started.
    $launcherPath = Join-Path $PSScriptRoot '.venv\Scripts\pythonw.exe'
    $processes = Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe'"
    $launchers = @($processes | Where-Object {
        $_.ExecutablePath -eq $launcherPath -and $_.CommandLine -like '*-m trading_desk run*'
    })
    $launcherIds = $launchers | ForEach-Object { $_.ProcessId }
    $daemons = @($processes | Where-Object { $launcherIds -contains $_.ParentProcessId })
    $daemons + $launchers |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Unregister-ScheduledTask -TaskName $TaskName -TaskPath '\' -Confirm:$false
    Write-Host "Removed '$TaskName'. Kept: config.toml and .state\ (see this script's help)."
}
