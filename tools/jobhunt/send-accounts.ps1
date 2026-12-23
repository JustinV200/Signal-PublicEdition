# send-accounts.ps1: hands the job-site logins account.ps1 keeps to `vault import`
# on another PC. `fleet migrate` runs it and pipes its output; the DPAPI passwords
# only open for this Windows user, so they can't travel as they are stored.
#
# Prints one UTF-8 JSON line:
#   {"v":1,"logins":[{"site","username","password"}],"pending":["site"],"unopened":["site"]}
# logins: "created" accounts. pending: sign-ups never confirmed, their passwords left
# here. unopened: created accounts whose password wouldn't decrypt.
#
# It prints passwords, so it refuses unless stdout is redirected and fleet's
# away.json says this PC is moving.

param(
    # Tests pass a made-up file.
    [string]$StatePath = (Join-Path $PSScriptRoot '.state\accounts.json')
)

$ErrorActionPreference = 'Stop'

if (-not [Console]::IsOutputRedirected) {
    [Console]::Error.WriteLine('send-accounts.ps1 prints passwords: it only writes to a pipe (fleet migrate).')
    exit 1
}

$state = $null
try {
    $away = Join-Path $PSScriptRoot '..\fleet\.state\away.json'
    $state = (Get-Content -Raw -Encoding UTF8 -LiteralPath $away | ConvertFrom-Json).state
} catch {
    # Missing or unreadable: the refusal below is the answer.
    $state = $null
}
if (-not ($state -is [string] -and $state -ceq 'moving')) {
    [Console]::Error.WriteLine('No move from this PC is going on; see `fleet status`.')
    exit 1
}

$accounts = @()
if (Test-Path -LiteralPath $StatePath) {
    try {
        $json = Get-Content -Raw -Encoding UTF8 -LiteralPath $StatePath | ConvertFrom-Json
        if ($json) { $accounts = @($json.PSObject.Properties) }
    } catch {
        # Not the parser's own message: it quotes the file.
        [Console]::Error.WriteLine("couldn't read $StatePath")
        exit 1
    }
}

$logins = @()
$pending = @()
$unopened = @()
foreach ($account in $accounts) {
    $entry = $account.Value
    if ($entry.status -ne 'created') {
        $pending += $account.Name
        continue
    }
    try {
        $secure = ConvertTo-SecureString $entry.password
        $password = (New-Object System.Net.NetworkCredential('', $secure)).Password
    } catch {
        $unopened += $account.Name
        continue
    }
    $logins += [pscustomobject]@{ site = $account.Name; username = [string]$entry.email; password = $password }
}

$line = [pscustomobject]@{ v = 1; logins = $logins; pending = $pending; unopened = $unopened } |
    ConvertTo-Json -Depth 3 -Compress
# Straight to the stream: PowerShell 5.1 would write a pipe in the console's code page.
$bytes = (New-Object System.Text.UTF8Encoding $false).GetBytes($line)
$stdout = [Console]::OpenStandardOutput()
$stdout.Write($bytes, 0, $bytes.Length)
$stdout.Flush()
