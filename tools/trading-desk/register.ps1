<#
.SYNOPSIS
Sets up the trading desk: venv and an at-login task that runs the daemon.

.DESCRIPTION
Run it once from anywhere (no admin needed). It
  1. syncs the tool's venv (`uv sync`);
  2. registers a per-user logon task that runs `trading-desk run` with no console window.
Safe to run again. Undo with unregister.ps1.
With -TaskOnly, only step 2 runs (setup does the sync itself).

.PARAMETER TaskName
Overrides the task name, e.g. to test with a throwaway name.

.PARAMETER TaskOnly
Only registers the at-login scheduled task, no uv sync.

.PARAMETER RunNow
Starts the task once right after registering it.

.EXAMPLE
.\tools\trading-desk\register.ps1 -WhatIf
.\tools\trading-desk\register.ps1 -RunNow
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [string]$TaskName = 'Signal trading-desk daemon',
    [switch]$TaskOnly,
    [switch]$RunNow
)
$ErrorActionPreference = 'Stop'

$toolRoot = $PSScriptRoot
$repoRoot = (Resolve-Path (Join-Path $toolRoot '..\..')).Path
# uvw is uv's windowless build; with pythonw the daemon opens no console.
$uvw = (Get-Command uvw.exe).Source
$uv = (Get-Command uv.exe).Source

if ($PSCmdlet.ShouldProcess($TaskName, 'Set up the trading desk')) {
    if (-not $TaskOnly) {
        # 'Continue' because Windows PowerShell can turn a native command's stderr into
        # terminating errors; the exit code is checked instead.
        $ErrorActionPreference = 'Continue'
        & $uv sync --project $toolRoot --frozen
        $syncCode = $LASTEXITCODE
        $ErrorActionPreference = 'Stop'
        if ($syncCode -ne 0) { throw 'uv sync failed.' }
    }

    # pythonw -m because the console script would open a window. No time limit; IgnoreNew so a
    # second start can't double the daemon (two daemons would place orders twice).
    $action = New-ScheduledTaskAction -Execute $uvw `
        -Argument "run --project `"$toolRoot`" --frozen --no-sync pythonw -m trading_desk run" `
        -WorkingDirectory $repoRoot
    $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit ([TimeSpan]::Zero) `
        -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
    Register-ScheduledTask -TaskName $TaskName -TaskPath '\' -Action $action `
        -Trigger $trigger -Principal $principal -Settings $settings -Force `
        -Description 'Signal: trading desk daemon (tools/trading-desk).' | Out-Null
    Write-Host "Registered '$TaskName': at logon."

    if ($RunNow) {
        Start-ScheduledTask -TaskName $TaskName -TaskPath '\'
        Write-Host 'Started. State and logs: tools\trading-desk\.state'
    }
}
