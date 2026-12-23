<#
.SYNOPSIS
Stops and removes the rcs daemon's logon task (no admin needed).

.DESCRIPTION
Ends a running daemon (which stops its gmcli sync) and deletes the task named in
schedule.psd1. The pairing, archive and state in tools\rcs\.state\ are kept.

.PARAMETER TaskName
Overrides the task name from schedule.psd1, e.g. to remove a throwaway test task.

.EXAMPLE
.\tools\rcs\unregister.ps1 -WhatIf
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$TaskName
)
$ErrorActionPreference = 'Stop'

$config = Import-PowerShellDataFile (Join-Path $PSScriptRoot 'schedule.psd1')
if (-not $TaskName) { $TaskName = $config.TaskName }

$task = Get-ScheduledTask -TaskName $TaskName -TaskPath $config.TaskPath -ErrorAction SilentlyContinue
if (-not $task) {
    Write-Host "No scheduled task '$TaskName'; nothing to remove."
    return
}
if ($PSCmdlet.ShouldProcess("$($config.TaskPath)$TaskName", 'Stop and unregister scheduled task')) {
    Stop-ScheduledTask -TaskName $TaskName -TaskPath $config.TaskPath
    # Stopping the task kills only uvw.exe; the daemon's pythonw processes outlive it
    # (T0, 2026-11-16). Killing them ends gmcli sync too (its kill-on-close job).
    # Only this checkout's daemon: its venv launcher, and the base pythonw it started.
    $launcherPath = Join-Path $PSScriptRoot '.venv\Scripts\pythonw.exe'
    $processes = Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe'"
    $launchers = @($processes | Where-Object {
        $_.ExecutablePath -eq $launcherPath -and $_.CommandLine -like '*-m rcs_tool daemon*'
    })
    $launcherIds = $launchers | ForEach-Object { $_.ProcessId }
    $daemons = @($processes | Where-Object { $launcherIds -contains $_.ParentProcessId })
    # SilentlyContinue: killing one may end the other first (the launcher's job kills its child).
    $daemons + $launchers |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Unregister-ScheduledTask -TaskName $TaskName -TaskPath $config.TaskPath -Confirm:$false
    Write-Host "Removed '$TaskName'."
}
