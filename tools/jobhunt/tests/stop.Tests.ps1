# stop.Tests.ps1: Pester 3 tests for stop.ps1 (tools/jobhunt), with fake processes only.
#
#   powershell -NoProfile -Command "Invoke-Pester tools\jobhunt\tests\stop.Tests.ps1"
#
# A parent powershell run with -File on a fake run script stands in for run.ps1, whose
# script starts a sleeping child powershell as "claude". A bystander whose -Command only
# quotes the fake path, with its own sleeping child, must survive.
# A second case checks a log that already has its end line gets no stop line.
# Every process here is started and stopped by its own PID, never by image name.

$script = Join-Path $PSScriptRoot '..\stop.ps1'
$status = Join-Path $PSScriptRoot '..\status.ps1'

function Wait-ForChild([int]$ParentId) {
    # The parent's first powershell child process id, once it has started (up to 15 s).
    for ($i = 0; $i -lt 30; $i++) {
        $child = Get-CimInstance Win32_Process -Filter "ParentProcessId=$ParentId AND Name='powershell.exe'" | Select-Object -First 1
        if ($child) { return [int]$child.ProcessId }
        Start-Sleep -Milliseconds 500
    }
    throw 'the fake run never started its child'
}

function Stop-ByPid([int]$ProcessId) {
    # 0 means the id was never found (the test failed before it): nothing to stop.
    if ($ProcessId -le 0) { return }
    Stop-Process -Id $ProcessId -Force -ErrorAction SilentlyContinue
}

Describe 'stop.ps1' {
    It "kills the run's child tree, logs the stop where status.ps1 reads it, launched by <Launch> path" -TestCases @(@{ Launch = 'full' }, @{ Launch = 'relative' }) {
        param($Launch)
        # One folder per case: TestDrive is shared by the cases.
        $root = Join-Path $TestDrive $Launch
        $fakeDir = Join-Path $root 'tools\jobhunt'
        New-Item -ItemType Directory -Force $fakeDir | Out-Null
        $fake = Join-Path $fakeDir 'fake-run.ps1'
        $logs = Join-Path $root 'logs'
        New-Item -ItemType Directory $logs | Out-Null
        $log = Join-Path $logs '2026-12-15-140001.log'
        Set-Content $log '2026-12-15T14:00:01 claude: fake' -Encoding utf8
        # A second start found the lock held: its newer log isn't a real run (status.ps1 skips it).
        $lockLog = Join-Path $logs '2026-12-15-140500.log'
        Set-Content $lockLog '2026-12-15T14:05:00 lock held by another run; exiting (test)' -Encoding utf8

        Set-Content $fake '& powershell -NoProfile -Command Start-Sleep -Seconds 300' -Encoding utf8
        $fileArg = if ($Launch -eq 'full') { "`"$fake`"" } else { 'tools\jobhunt\fake-run.ps1' }
        $parent = Start-Process powershell -ArgumentList '-NoProfile', '-File', $fileArg -WorkingDirectory $root -PassThru -WindowStyle Hidden
        $bystanderArgs = "-NoProfile -Command `"Get-Content '$fake' -ErrorAction SilentlyContinue; & powershell -NoProfile -Command Start-Sleep -Seconds 300`""
        $bystander = Start-Process powershell -ArgumentList $bystanderArgs -PassThru -WindowStyle Hidden
        $childId = 0
        $bystanderChildId = 0
        try {
            $childId = Wait-ForChild $parent.Id
            $bystanderChildId = Wait-ForChild $bystander.Id

            $line = & $script -RunScript $fake -LogDir $logs -WaitSeconds 10 | Select-Object -Last 1
            $LASTEXITCODE | Should Be 0
            ($line | ConvertFrom-Json).words | Should Be 'run stopped'
            Get-Process -Id $childId -ErrorAction SilentlyContinue | Should BeNullOrEmpty
            Get-Process -Id $bystander.Id -ErrorAction SilentlyContinue | Should Not BeNullOrEmpty
            Get-Process -Id $bystanderChildId -ErrorAction SilentlyContinue | Should Not BeNullOrEmpty
            (Get-Content $log -Raw).Contains('stopped by the owner') | Should Be $true
            (Get-Content $lockLog -Raw).Contains('stopped by the owner') | Should Be $false

            # run.ps1 then logs its end line; status.ps1 must read the run as stopped.
            Add-Content $log "$(Get-Date -Format s) run ended with code 1" -Encoding utf8
            $statusLine = & $status -LogDir $logs | Select-Object -Last 1
            ($statusLine | ConvertFrom-Json).words | Should Be 'last run stopped by you (2026-12-15 14:00)'

            $line = & $script -RunScript $fake -LogDir $logs -WaitSeconds 10 | Select-Object -Last 1
            $LASTEXITCODE | Should Be 1
            ($line | ConvertFrom-Json).words | Should Be 'no run is going'
        } finally {
            Stop-ByPid $parent.Id
            Stop-ByPid $childId
            Stop-ByPid $bystander.Id
            Stop-ByPid $bystanderChildId
        }
    }

    It 'writes no stop line into a log whose run already ended' {
        # A run is found, but the newest real log already has run.ps1's end line.
        $root = Join-Path $TestDrive 'ended'
        $logs = Join-Path $root 'logs'
        New-Item -ItemType Directory -Force $logs | Out-Null
        $fake = Join-Path $root 'fake-run.ps1'
        Set-Content $fake '& powershell -NoProfile -Command Start-Sleep -Seconds 300' -Encoding utf8
        $log = Join-Path $logs '2026-12-15-140001.log'
        Set-Content $log "2026-12-15T14:00:01 claude: fake`n2026-12-15T14:10:00 run ended with code 0" -Encoding utf8
        $parent = Start-Process powershell -ArgumentList '-NoProfile', '-File', "`"$fake`"" -PassThru -WindowStyle Hidden
        $childId = 0
        try {
            $childId = Wait-ForChild $parent.Id
            $line = & $script -RunScript $fake -LogDir $logs -WaitSeconds 10 | Select-Object -Last 1
            ($line | ConvertFrom-Json).words | Should Be 'run stopped'
            (Get-Content $log -Raw).Contains('stopped by the owner') | Should Be $false
        } finally {
            Stop-ByPid $parent.Id
            Stop-ByPid $childId
        }
    }
}
