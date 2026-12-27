# run.ps1: one headless job-application run (tools/jobhunt).
#
# Asks `jobhunt run-context` (uv) for this run's settings and writes them, with the
# owner's notes, to .logs/<timestamp>.run.md. Then starts `claude -p` from the repo
# root with the browser-jobs MCP server added, on the model the Job hunt page set
# (opus until changed); the run follows life/areas/job-search/runbook.md and reads
# that file. When runs are paused it logs why and exits 0 without starting claude.
# Before the run and after it, `jobhunt questions sync` keeps the form questions the run
# couldn't answer on Home and pulls the answers given there into profile.md (a failure is
# logged and the run goes on).
# Output goes to .logs/<timestamp>.log.
# A lock file keeps two runs from overlapping.
# The scheduled task (install-schedule.ps1) calls this; you can run it by hand.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File tools\jobhunt\run.ps1 [-DryRun]
#
# -DryRun takes the lock, writes the run context and logs the command it would run,
# without running it (and without the questions sync).
# Exit codes: 2 lock held by another run, 3 claude not found, 4 lock file
# couldn't be opened for another reason, 5 jobhunt's settings couldn't be read,
# 124 run timed out; else claude's code.

param([switch]$DryRun)

$ErrorActionPreference = 'Stop'

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$LogDir = Join-Path $PSScriptRoot '.logs'
$LockPath = Join-Path $LogDir 'run.lock'
$JobsProfile = Join-Path $RepoRoot 'tools\browser\.profile-jobs'
# Under the scheduled task's 3 h limit, so this script (not Task Scheduler,
# which kills only powershell) ends the run and its whole process tree.
$RunTimeoutMs = 165 * 60 * 1000
# The settings read may run uv's first sync of the jobhunt venv, so it gets 5 minutes;
# so does the questions sync before a run. The one after it gets 2 minutes, so the worst case
# (165 min + 2 min) stays under the 3 h limit.
$ContextTimeoutMs = 5 * 60 * 1000
$AfterSyncTimeoutMs = 2 * 60 * 1000
# Each job-notices call (before and after the run); kept short so a run still ends inside the task's limit.
$NoticesTimeoutMs = 6 * 60 * 1000
# Same code as GNU timeout, so a timed-out run reads as one in the log.
$TimeoutExitCode = 124
# Win32 ERROR_SHARING_VIOLATION: another process holds the file open.
$SharingViolation = 32

New-Item -ItemType Directory -Force $LogDir | Out-Null
$stamp = Get-Date -Format 'yyyy-MM-dd-HHmmss'
$LogPath = Join-Path $LogDir "$stamp.log"
$ContextPath = Join-Path $LogDir "$stamp.run.md"

function Write-Log([string]$Message) {
    # Every line gets a timestamp so the log reads on its own.
    $line = '{0} {1}' -f (Get-Date -Format 's'), $Message
    Add-Content -Path $LogPath -Value $line -Encoding utf8
}

function Find-Claude {
    # Returns the claude executable's path, or $null. PATH first, then the usual
    # install spots: npm global, the native installer, the VS Code extension's
    # bundled binary (newest version wins).
    $onPath = Get-Command claude -ErrorAction SilentlyContinue
    if ($onPath) { return $onPath.Source }
    $candidates = @(
        (Join-Path $env:APPDATA 'npm\claude.cmd'),
        (Join-Path $env:USERPROFILE '.local\bin\claude.exe')
    )
    foreach ($path in $candidates) { if (Test-Path $path) { return $path } }
    $extensions = Join-Path $env:USERPROFILE '.vscode\extensions'
    $bundled = Get-ChildItem $extensions -Directory -Filter 'anthropic.claude-code-*' -ErrorAction SilentlyContinue |
        Sort-Object { [version](($_.Name -split '-')[2]) } -Descending |
        ForEach-Object { Join-Path $_.FullName 'resources\native-binary\claude.exe' } |
        Where-Object { Test-Path $_ } |
        Select-Object -First 1
    return $bundled
}

function Find-Uv {
    # Returns the uv executable's path, or $null. PATH first, then uv's usual install spots.
    $onPath = Get-Command uv -ErrorAction SilentlyContinue
    if ($onPath) { return $onPath.Source }
    foreach ($path in @((Join-Path $env:USERPROFILE '.local\bin\uv.exe'), (Join-Path $env:USERPROFILE '.cargo\bin\uv.exe'))) {
        if (Test-Path $path) { return $path }
    }
    return $null
}

function Invoke-JobhuntCli([string[]]$CliArgs, [string]$Tag, [int]$TimeoutMs) {
    # Runs `jobhunt <CliArgs>` through uv and returns @{Code; Out; Err}: the exit code (-1 when
    # it never ran or timed out, with the words in Err) and the last non-empty line of each
    # stream. No --no-sync, so the first run after landing syncs the venv itself. Output goes
    # to side files so uv's stderr can't throw under ErrorActionPreference Stop.
    $result = @{ Code = -1; Out = ''; Err = '' }
    $outPath = Join-Path $LogDir "$stamp.$Tag-out.tmp"
    $errPath = Join-Path $LogDir "$stamp.$Tag-err.tmp"
    try {
        $uv = Find-Uv
        if (-not $uv) { $result.Err = 'uv not found (PATH, ~\.local\bin, ~\.cargo\bin)'; return $result }
        $uvArgs = @('run', '--project', "`"$PSScriptRoot`"", '--frozen', 'jobhunt') + $CliArgs
        $proc = Start-Process -FilePath $uv -ArgumentList $uvArgs -WorkingDirectory $RepoRoot -NoNewWindow -PassThru `
            -RedirectStandardOutput $outPath -RedirectStandardError $errPath
        # Touching Handle now keeps ExitCode readable after exit (a PowerShell 5.1 quirk).
        $null = $proc.Handle
        if (-not $proc.WaitForExit($TimeoutMs)) {
            Stop-ProcessTree $proc.Id
            $result.Err = "jobhunt $($CliArgs[0]) timed out"
            return $result
        }
        $result.Code = $proc.ExitCode
        $result.Err = @(Get-Content $errPath -ErrorAction SilentlyContinue | Where-Object { $_ }) | Select-Object -Last 1
        $result.Out = @(Get-Content $outPath -ErrorAction SilentlyContinue | Where-Object { $_ }) | Select-Object -Last 1
        return $result
    } catch {
        $result.Err = $_.Exception.Message
        return $result
    } finally {
        Remove-Item $outPath, $errPath -ErrorAction SilentlyContinue
    }
}

function Read-RunContext {
    # Runs `jobhunt run-context` and returns its parsed JSON line, or $null after logging why not.
    $result = Invoke-JobhuntCli @('run-context', '--out', "`"$ContextPath`"") 'context' $ContextTimeoutMs
    if ($result.Code -ne 0) {
        $why = if ($result.Code -eq -1) { $result.Err } else { "exit $($result.Code): $($result.Err)" }
        Write-Log "couldn't read jobhunt's settings: $why"
        return $null
    }
    try {
        return $result.Out | ConvertFrom-Json
    } catch {
        Write-Log "couldn't read jobhunt's settings: $($_.Exception.Message)"
        return $null
    }
}

function Sync-Questions([int]$TimeoutMs) {
    # Keeps the form questions on Home and pulls answers given there into profile.md. A
    # failure is logged and never stops the run (the next sync fixes it).
    $result = Invoke-JobhuntCli @('questions', 'sync') 'sync' $TimeoutMs
    if ($result.Code -eq 0) { Write-Log "questions sync: $($result.Out)" }
    else { Write-Log "questions sync failed: $($result.Err)" }
}

function Stop-JobsEdge {
    # Kills any Edge left on .profile-jobs, e.g. by a run this script couldn't
    # clean up (Task Scheduler or a user ended it). The main browser's
    # .profile is never matched: the path must end right after .profile-jobs.
    $pattern = '--user-data-dir="?' + [regex]::Escape($JobsProfile) + '("|\s|$)'
    Get-CimInstance Win32_Process -Filter "Name='msedge.exe'" |
        Where-Object { $_.CommandLine -match $pattern } |
        ForEach-Object {
            Write-Log "stopping leftover jobs Edge (pid $($_.ProcessId))"
            Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        }
}

function Stop-ProcessTree([int]$ProcessId) {
    # Kills a process and all its children. Through cmd so taskkill's stderr
    # (e.g. "process not found" when it already exited) can't throw under
    # ErrorActionPreference Stop; its output goes to the log either way.
    cmd.exe /c "taskkill.exe /T /F /PID $ProcessId 2>&1" | ForEach-Object { Write-Log "$_" }
}

function Send-Notices {
    # Emails the owner through tools/job-notices: employer replies with prep notes,
    # standout jobs, rundowns and weekly totals. Best effort: a failure or timeout is
    # logged (the tool also puts it in the brief) and never affects the run.
    $outPath = Join-Path $LogDir "$stamp.notices.tmp"
    $errPath = Join-Path $LogDir "$stamp.notices-err.tmp"
    try {
        $proc = Start-Process -FilePath 'uv' -ArgumentList 'run --project tools/job-notices --frozen --no-dev job-notices' `
            -WorkingDirectory $RepoRoot -NoNewWindow -PassThru -RedirectStandardOutput $outPath -RedirectStandardError $errPath
        $null = $proc.Handle
        if ($proc.WaitForExit($NoticesTimeoutMs)) { Write-Log "job-notices exited $($proc.ExitCode)" }
        else {
            Write-Log "job-notices passed $($NoticesTimeoutMs / 60000) min; killing it"
            Stop-ProcessTree $proc.Id
        }
        foreach ($path in @($outPath, $errPath)) {
            Get-Content $path | ForEach-Object { Write-Log "job-notices: $_" }
            Remove-Item $path
        }
    } catch { Write-Log "job-notices failed: $($_.Exception.Message)" }
}

function Invoke-Claude([string]$Claude, [string[]]$ClaudeArgs) {
    # Runs claude with output to side files, waits up to $RunTimeoutMs, kills
    # the whole tree (MCP servers, browser tool, Edge) on timeout. Returns the
    # exit code, 124 on timeout. The output always reaches the log.
    $outPath = Join-Path $LogDir "$stamp.stdout.tmp"
    $errPath = Join-Path $LogDir "$stamp.stderr.tmp"
    $inPath = Join-Path $LogDir 'empty-stdin.txt'
    # Empty stdin: claude -p reads piped stdin and would wait on an open one.
    Set-Content -Path $inPath -Value $null
    # Start-Process joins arguments with spaces, so quote any that have them.
    $quoted = $ClaudeArgs | ForEach-Object { if ($_ -match '\s') { '"' + $_ + '"' } else { $_ } }
    try {
        $proc = Start-Process -FilePath $Claude -ArgumentList $quoted -WorkingDirectory $RepoRoot -NoNewWindow -PassThru `
            -RedirectStandardInput $inPath -RedirectStandardOutput $outPath -RedirectStandardError $errPath
        # Touching Handle now keeps ExitCode readable after exit (a PowerShell 5.1 quirk).
        $null = $proc.Handle
        if ($proc.WaitForExit($RunTimeoutMs)) { return $proc.ExitCode }
        Write-Log "run passed $($RunTimeoutMs / 60000) min; killing claude's process tree"
        Stop-ProcessTree $proc.Id
        return $TimeoutExitCode
    } finally {
        # Each step catches and logs its own failure, so neither can replace the
        # exit code being returned.
        foreach ($path in @($outPath, $errPath)) {
            if (-not (Test-Path $path)) { continue }
            try { Get-Content $path | Add-Content -Path $LogPath -Encoding utf8 }
            catch { Write-Log "couldn't copy ${path}: $($_.Exception.Message)" }
            try { Remove-Item $path }
            catch { Write-Log "couldn't remove ${path}: $($_.Exception.Message)" }
        }
    }
}

# The lock is an exclusively opened file: Windows frees it when this process
# exits, even on a crash, so a stale lock can't block later runs.
try {
    $lock = [System.IO.File]::Open($LockPath, 'OpenOrCreate', 'ReadWrite', 'None')
} catch {
    $ex = $_.Exception
    if ($ex.InnerException) { $ex = $ex.InnerException }
    if (($ex.HResult -band 0xFFFF) -eq $SharingViolation) {
        Write-Log "lock held by another run; exiting ($($ex.Message))"
        exit 2
    }
    Write-Log "couldn't open the lock file $LockPath; exiting ($($ex.Message))"
    exit 4
}

try {
    # A shutdown, logoff or Task Scheduler kill ends this process with no
    # finally, so no end line: status.ps1 checks this pid to spot that soon.
    Write-Log "run.ps1 pid $PID"
    $claude = Find-Claude
    if (-not $claude) {
        Write-Log 'claude executable not found (PATH, %APPDATA%\npm, ~\.local\bin, VS Code extension); exiting'
        exit 3
    }
    # The settings are read under the lock, so a paused run still counts as a run in progress,
    # and before the sync, so a run with missing settings stops before it does anything.
    $context = Read-RunContext
    if (-not $context) { exit 5 }
    # Answers given on Home reach profile.md before claude reads it.
    if ($DryRun) { Write-Log 'dry run: questions sync skipped' } else { Sync-Questions $ContextTimeoutMs }
    if ($context.paused) {
        Write-Log 'paused: not starting claude'
        Write-Log $context.words
        exit 0
    }
    if ($context.capped) { Write-Log ('model: ' + $context.capped) }
    $claudeArgs = @('-p', $context.prompt, '--mcp-config', 'tools/jobhunt/mcp-jobs.json', '--permission-mode', 'bypassPermissions', '--model', $context.model)
    Write-Log "claude: $claude"
    Write-Log ('args: ' + ($claudeArgs -join ' '))
    if ($DryRun) {
        Write-Log 'dry run: not starting claude'
        exit 0
    }
    # Stays 1 if Invoke-Claude throws (e.g. claude couldn't start).
    $code = 1
    try {
        Send-Notices
        Stop-JobsEdge
        $code = Invoke-Claude $claude $claudeArgs
    } finally {
        Stop-JobsEdge
        Write-Log "run ended with code $code"
        # After the end line, so a slow sync can't make the run look unfinished; new
        # questions reach Home even when the run timed out or crashed.
        Sync-Questions $AfterSyncTimeoutMs
        Send-Notices
    }
    exit $code
} finally {
    $lock.Dispose()
}
