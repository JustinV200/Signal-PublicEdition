# install-schedule.ps1: registers (or with -Uninstall removes) the Task Scheduler
# task that runs run.ps1 at the times set on the console's Job hunt page
# (tools/jobhunt; 09:00, 14:00 and 20:00 daily until they're changed).
#
# The run times and days come from `jobhunt plan --json` (tools/jobhunt/config.toml),
# or from a plan file the jobhunt CLI hands over: {"times": [...], "days": [...], "daily": bool}.
# Runs as the current user, only while logged on, without elevation, so no admin
# rights are needed. Missed runs (PC off or asleep) start when it's available,
# it wakes the PC for a run, and a failed start is retried.
# Also copies browser-jobs.example.toml to tools/browser/browser-jobs.toml if
# that local, gitignored config doesn't exist yet.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\jobhunt\install-schedule.ps1 [-Uninstall] [-TriggersOnly] [-PlanFile <json>] [-DryRun]
#
# -TriggersOnly only replaces the existing task's triggers (it keeps the task's
# enabled/disabled state); it prints "no task" and exits 3 when the task doesn't exist.
# -DryRun prints the plan as JSON and changes nothing.

param([switch]$Uninstall, [switch]$TriggersOnly, [string]$PlanFile, [switch]$DryRun)

$ErrorActionPreference = 'Stop'

$TaskName = 'Signal job applications'
# A stuck run is stopped after this long so it can't block the next one. Above
# run.ps1's own 165-minute kill. Runs can now be closer than that: the task's
# MultipleInstances IgnoreNew plus run.ps1's lock make a run that's still going
# skip the next trigger.
$TimeLimit = New-TimeSpan -Hours 3
# If the task fails to start, Task Scheduler retries this often, this many times.
$RestartInterval = New-TimeSpan -Minutes 10
$RestartCount = 3
$DayNames = @{ mon = 'Monday'; tue = 'Tuesday'; wed = 'Wednesday'; thu = 'Thursday'; fri = 'Friday'; sat = 'Saturday'; sun = 'Sunday' }

if ($Uninstall) {
    if ($DryRun) {
        # Only says what would go: -DryRun never changes the task.
        Write-Output "dry run: would remove '$TaskName' (if it exists)"
        exit 0
    }
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Output "removed '$TaskName' (if it existed)"
    exit 0
}

function Find-Uv {
    # PATH first, then uv's usual install spots.
    $onPath = Get-Command uv -ErrorAction SilentlyContinue
    if ($onPath) { return $onPath.Source }
    foreach ($path in @((Join-Path $env:USERPROFILE '.local\bin\uv.exe'), (Join-Path $env:USERPROFILE '.cargo\bin\uv.exe'))) {
        if (Test-Path $path) { return $path }
    }
    throw 'uv not found (PATH, ~\.local\bin, ~\.cargo\bin)'
}

if ($PlanFile) {
    $plan = Get-Content -Raw $PlanFile | ConvertFrom-Json
} else {
    # No --no-sync: a hand run before setup synced the venv still works.
    $planText = & (Find-Uv) run --project $PSScriptRoot --frozen jobhunt plan --json
    if ($LASTEXITCODE -ne 0) { throw "jobhunt plan failed (exit $LASTEXITCODE)" }
    $plan = $planText | ConvertFrom-Json
}
$times = @($plan.times)
$days = @($plan.days)
if ($times.Count -eq 0) { throw 'the plan has no run times' }
if ($DryRun) {
    @{ task = $TaskName; times = $times; days = $days; daily = [bool]$plan.daily } | ConvertTo-Json -Compress
    exit 0
}

if ($plan.daily) {
    $triggers = $times | ForEach-Object { New-ScheduledTaskTrigger -Daily -At $_ }
} else {
    $weekdays = $days | ForEach-Object { $DayNames[$_] }
    $triggers = $times | ForEach-Object { New-ScheduledTaskTrigger -Weekly -DaysOfWeek $weekdays -At $_ }
}

if ($TriggersOnly) {
    if (-not (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue)) {
        Write-Output 'no task'
        exit 3
    }
    # Set-ScheduledTask changes only the triggers: the task stays enabled or disabled as it was.
    Set-ScheduledTask -TaskName $TaskName -Trigger $triggers | Out-Null
    Write-Output "updated '$TaskName' triggers: $($times -join ', ')"
    exit 0
}

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$browserConfig = Join-Path $repoRoot 'tools\browser\browser-jobs.toml'
if (-not (Test-Path $browserConfig)) {
    Copy-Item (Join-Path $PSScriptRoot 'browser-jobs.example.toml') $browserConfig
    Write-Output "created $browserConfig"
}

# conhost --headless runs PowerShell with no window at all (-WindowStyle Hidden
# still flashes one at every trigger).
$runScript = Join-Path $PSScriptRoot 'run.ps1'
$action = New-ScheduledTaskAction -Execute 'conhost.exe' -WorkingDirectory $repoRoot `
    -Argument "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$runScript`""
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -MultipleInstances IgnoreNew `
    -ExecutionTimeLimit $TimeLimit -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -RestartCount $RestartCount -RestartInterval $RestartInterval

Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $triggers -Principal $principal `
    -Settings $settings -Description 'Signal: one headless job-application run (tools/jobhunt/run.ps1).' -Force | Out-Null
Write-Output "registered '$TaskName' at $($times -join ', ')"
