<#
.SYNOPSIS
Stops and removes the scheduler daemon's logon task (no admin needed).

.DESCRIPTION
Ends a running daemon and deletes the task named 'Signal scheduler daemon'. The items,
history and other files in tools\scheduler\.state\ are kept.

.PARAMETER TaskName
Overrides the task name, e.g. to remove a throwaway test task.

.EXAMPLE
.\tools\scheduler\unregister.ps1 -WhatIf
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$TaskName = 'Signal scheduler daemon'
)
$ErrorActionPreference = 'Stop'

$taskPath = '\'
$task = Get-ScheduledTask -TaskName $TaskName -TaskPath $taskPath -ErrorAction SilentlyContinue
if (-not $task) {
    Write-Host "No scheduled task '$TaskName'; nothing to remove."
    return
}
if ($PSCmdlet.ShouldProcess("$taskPath$TaskName", 'Stop and unregister scheduled task')) {
    Stop-ScheduledTask -TaskName $TaskName -TaskPath $taskPath
    # Stopping the task kills only uvw.exe; the daemon's pythonw processes outlive it.
    # Only this checkout's daemon: its venv launcher, and the base pythonw it started.
    $launcherPath = Join-Path $PSScriptRoot '.venv\Scripts\pythonw.exe'
    $processes = Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe'"
    $launchers = @($processes | Where-Object {
        $_.ExecutablePath -eq $launcherPath -and $_.CommandLine -like '*-m signal_scheduler daemon*'
    })
    $launcherIds = $launchers | ForEach-Object { $_.ProcessId }
    $daemons = @($processes | Where-Object { $launcherIds -contains $_.ParentProcessId })
    # SilentlyContinue: killing one may end the other first.
    $daemons + $launchers |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Unregister-ScheduledTask -TaskName $TaskName -TaskPath $taskPath -Confirm:$false
    Write-Host "Removed '$TaskName'."
}
