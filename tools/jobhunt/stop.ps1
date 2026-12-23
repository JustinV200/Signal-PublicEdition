# stop.ps1: stops the job runner's current run (tools/jobhunt), for the console's Stop run.
#
# Why not Stop-ScheduledTask: Task Scheduler ends only the top process (run.ps1's
# comment says the same). That would leave claude, its MCP servers and the jobs Edge
# running, and the log without its "run ended" line.
# Instead this finds the powershell.exe launched with -File run.ps1 (by its full path or a
# relative one from the repo root), writes "stopped by the owner" into the newest real
# log if that run hasn't ended yet, then kills each of the run's children (claude's tree) by PID with taskkill /T /F, as run.ps1's own timeout does.
# run.ps1 then logs "run ended with code N", closes the jobs Edge and exits by itself.
# It never kills anything by image name: every kill is by a PID found this way.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\jobhunt\stop.ps1
#
# -RunScript, -LogDir and -WaitSeconds exist for the tests (fake run script, fixture logs).
# Prints one JSON line {words, fix, command}. Exit codes: 0 stopped, 1 no run is going.

param(
    [string]$RunScript = (Join-Path $PSScriptRoot 'run.ps1'),
    [string]$LogDir = (Join-Path $PSScriptRoot '.logs'),
    [int]$WaitSeconds = 20
)

$ErrorActionPreference = 'Stop'

$FullRunScript = [System.IO.Path]::GetFullPath($RunScript)

$StopLine = 'stopped by the owner from the console'
$LogNamePattern = '^\d{4}-\d{2}-\d{2}-\d{6}\.log$'

function Write-Summary([string]$Words) {
    $summary = [ordered]@{ words = $Words; fix = $null; command = $null }
    Write-Output ($summary | ConvertTo-Json -Compress)
}

function Get-FileArgument([string]$CommandLine) {
    # The path after powershell's -File switch, quoted or not; $null when there's none.
    if ($CommandLine -match '(?:^|\s)-File\s+(?:"([^"]+)"|(\S+))') {
        if ($Matches[1]) { return $Matches[1] }
        return $Matches[2]
    }
    return $null
}

function Test-IsRunScript([string]$Launched) {
    # True for the run script's full path, or a relative path naming at least its folder
    # and file (the README's hand run from the repo root: tools\jobhunt\run.ps1). A bare
    # run.ps1 isn't enough: it could be another folder's script. Known limit: a bare
    # run.ps1 started from inside tools\jobhunt isn't found. Also: a relative path doesn't say which
    # checkout it was started from (a process's working folder isn't readable here), so a
    # hand run of another checkout's tools\jobhunt\run.ps1 (a worktree) also matches and
    # is stopped.
    if (-not $Launched) { return $false }
    $path = ($Launched -replace '/', '\') -replace '^(\.\\)+', ''
    if ([System.IO.Path]::IsPathRooted($path)) {
        return $FullRunScript.Equals($path, [StringComparison]::OrdinalIgnoreCase)
    }
    return $path.Contains('\') -and
        $FullRunScript.EndsWith('\' + $path, [StringComparison]::OrdinalIgnoreCase)
}

function Find-RunProcesses {
    # powershell.exe processes launched with -File <run script>, the way the scheduled
    # task or the README's hand run does, so one that merely names the path (-Command,
    # Get-Content) isn't a run. The image name only picks which processes to look at;
    # kills stay by PID. This process is left out: the tests pass the fake path to it.
    Get-CimInstance Win32_Process -Filter "Name='powershell.exe'" |
        Where-Object {
            $_.ProcessId -ne $PID -and $_.CommandLine -and
            (Test-IsRunScript (Get-FileArgument $_.CommandLine))
        }
}

# The logs status.ps1 passes over (keep in step with its $SkipPatterns): not real runs.
$SkipPatterns = @('dry run: not starting claude', 'lock held by another run', 'paused: not starting claude')
# run.ps1's end line (keep in step with status.ps1's $EndPattern): a log that has it is a
# run that already ended, so the stop line can't belong there.
$EndLine = 'run ended with code'

function Read-Log([string]$Path) {
    # Copied from status.ps1 on purpose: it is published alone, so it can't share a helper.
    # ReadWrite sharing: run.ps1 may be appending to the newest log right now.
    $stream = [System.IO.FileStream]::new($Path, 'Open', 'Read', 'ReadWrite')
    try {
        $reader = [System.IO.StreamReader]::new($stream)
        return $reader.ReadToEnd()
    } finally {
        $stream.Dispose()
    }
}

function Test-IsRealRun([string]$Path) {
    $text = Read-Log $Path
    foreach ($pattern in $SkipPatterns) {
        if ($text.Contains($pattern)) { return $false }
    }
    return $true
}

function Add-StopLine {
    # The newest real run's log gets the stop line before anything is killed, so
    # status.ps1 reads the run as stopped by the owner, not failed. Logs of dry runs and
    # lock-held starts are skipped, as status.ps1 skips them; with no real log, or when the
    # newest one already has run.ps1's end line, nothing is written (the kill still happens).
    if (-not (Test-Path $LogDir)) { return }
    $log = Get-ChildItem $LogDir -File | Where-Object { $_.Name -match $LogNamePattern } |
        Sort-Object Name -Descending | Where-Object { Test-IsRealRun $_.FullName } |
        Select-Object -First 1
    if (-not $log) { return }
    # The newest real run already ended: the run being stopped has no log of its own yet
    # (or writes elsewhere), so nothing is written rather than marking a finished run.
    if ((Read-Log $log.FullName).Contains($EndLine)) { return }
    $line = '{0} {1}' -f (Get-Date -Format 's'), $StopLine
    Add-Content -Path $log.FullName -Value $line -Encoding utf8
}

$runs = @(Find-RunProcesses)
if ($runs.Count -eq 0) {
    Write-Summary 'no run is going'
    exit 1
}
Add-StopLine
foreach ($run in $runs) {
    $children = @(Get-CimInstance Win32_Process -Filter "ParentProcessId=$($run.ProcessId)")
    foreach ($child in $children) {
        # Through cmd so taskkill's stderr ("process not found" when it already
        # exited) can't throw under ErrorActionPreference Stop.
        $null = cmd.exe /c "taskkill.exe /T /F /PID $($child.ProcessId) 2>&1"
    }
    Wait-Process -Id $run.ProcessId -Timeout $WaitSeconds -ErrorAction SilentlyContinue
}
Write-Summary 'run stopped'
exit 0
