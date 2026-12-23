# send-accounts.Tests.ps1: Pester 3 tests for send-accounts.ps1 (tools/jobhunt), on a
# made-up accounts file in TestDrive. DPAPI seals only throwaway strings.
#
#   powershell -NoProfile -Command "Invoke-Pester tools\jobhunt\tests\send-accounts.Tests.ps1"

$original = Join-Path $PSScriptRoot '..\send-accounts.ps1'

# The script reads fleet's away.json beside its own folder, so it runs from a made-up tree.
function New-Tree {
    $tree = Join-Path $TestDrive ([guid]::NewGuid())
    New-Item -ItemType Directory (Join-Path $tree 'tools\jobhunt'), (Join-Path $tree 'tools\fleet\.state') | Out-Null
    Copy-Item $original (Join-Path $tree 'tools\jobhunt')
    return $tree
}

function Set-Away([string]$Tree, [string]$Text) {
    [System.IO.File]::WriteAllText((Join-Path $Tree 'tools\fleet\.state\away.json'), $Text)
}

function Protect-MadeUp([string]$text) {
    ConvertTo-SecureString $text -AsPlainText -Force | ConvertFrom-SecureString
}

function Invoke-Send([string]$StatePath) {
    # Runs the script in its own process with stdout piped, as fleet does, and reads the
    # bytes as UTF-8.
    $info = New-Object System.Diagnostics.ProcessStartInfo 'powershell.exe'
    $info.Arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$script`" -StatePath `"$StatePath`""
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.StandardOutputEncoding = [System.Text.Encoding]::UTF8
    $info.StandardErrorEncoding = [System.Text.Encoding]::UTF8
    $process = [System.Diagnostics.Process]::Start($info)
    $err = $process.StandardError.ReadToEndAsync()
    $out = $process.StandardOutput.ReadToEnd()
    $process.WaitForExit()
    return @{ code = $process.ExitCode; out = $out; err = $err.Result }
}

Describe 'send-accounts.ps1' {
    $e = [string][char]0xE9
    $secret = "Made-up-$e-Pa55!"
    $held = 'Pending-Pa55!'
    $path = Join-Path $TestDrive 'accounts.json'
    $tree = New-Tree
    $script = Join-Path $tree 'tools\jobhunt\send-accounts.ps1'
    Set-Away $tree '{"v":1,"state":"moving","other":"newpc"}'
    $accounts = [pscustomobject]@{
        'acme.example.test' = @{ email = "me@example.test"; status = 'created'; password = (Protect-MadeUp $secret) }
        'wait.example.test' = @{ email = "me@example.test"; status = 'pending'; password = (Protect-MadeUp $held) }
        'broken.example.test' = @{ email = "me@example.test"; status = 'created'; password = '01000000not-dpapi' }
    }
    [System.IO.File]::WriteAllText($path, ($accounts | ConvertTo-Json -Depth 3))

    It 'prints created logins, and only names the pending and the unopenable' {
        $result = Invoke-Send $path
        $result.code | Should Be 0
        $sent = $result.out | ConvertFrom-Json
        $sent.v | Should Be 1
        @($sent.logins).Count | Should Be 1
        $sent.logins[0].site | Should Be 'acme.example.test'
        $sent.logins[0].username | Should Be 'me@example.test'
        $sent.logins[0].password | Should BeExactly $secret
        ($sent.pending -join ',') | Should Be 'wait.example.test'
        ($sent.unopened -join ',') | Should Be 'broken.example.test'
        $result.out.Contains($held) | Should Be $false
        $result.err | Should BeNullOrEmpty
    }

    It 'sends empty lists when there is no file yet' {
        $result = Invoke-Send (Join-Path $TestDrive 'none.json')
        $result.out | Should Be '{"v":1,"logins":[],"pending":[],"unopened":[]}'
    }

    It 'does not quote a file it cannot read' {
        $bad = Join-Path $TestDrive 'bad.json'
        [System.IO.File]::WriteAllText($bad, "{ $secret")
        $result = Invoke-Send $bad
        $result.code | Should Be 1
        $result.out | Should BeNullOrEmpty
        $result.err.Contains('Pa55') | Should Be $false
    }

    It 'refuses a stdout that is not redirected' {
        # A hidden console of its own, so stdout is that console and not our pipe.
        $arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$script`" -StatePath `"$path`""
        $process = Start-Process powershell.exe -ArgumentList $arguments -WindowStyle Hidden -Wait -PassThru
        $process.ExitCode | Should Be 1
    }

    It 'refuses unless this PC is moving' {
        $away = Join-Path $tree 'tools\fleet\.state\away.json'
        foreach ($text in $null, '{half', '{"state":"moved"}', '{"state":"arriving"}') {
            if ($null -eq $text) { Remove-Item $away } else { Set-Away $tree $text }
            $result = Invoke-Send $path
            $result.code | Should Be 1
            $result.out | Should BeNullOrEmpty
        }
    }
}
