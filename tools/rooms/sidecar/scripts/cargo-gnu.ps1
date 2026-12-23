# Local windows-gnu cargo wrapper for the rooms sidecar (any cargo args pass through):
#   .\tools\rooms\sidecar\scripts\cargo-gnu.ps1 build --release
#
# Why it exists: GNU ld can't link the cdylib targets that iroh and iroh-relay declare
# ("export ordinal too large"). This copies both crates from the cargo registry into
# .vendor/ with crate-type = ["lib"] and points cargo at them through --config patches.
# CI builds on MSVC and Linux and doesn't need any of this, so Cargo.toml stays clean.
# The patch rewrites Cargo.lock, so the script restores it afterwards.
# Cargo writes progress to stderr, which 'Stop' would treat as a failure; check exit codes instead.
$ErrorActionPreference = 'Continue'
$env:Path = "$env:USERPROFILE\.cargo\bin;$env:LOCALAPPDATA\mingw64\bin;$env:Path"
$crateDir = Split-Path -Parent $PSScriptRoot
$vendorDir = Join-Path $crateDir '.vendor'
$lockFile = Join-Path $crateDir 'Cargo.lock'
$lockBackup = Join-Path $vendorDir 'Cargo.lock.orig'
$crateTypePattern = 'crate-type = \[\s*"lib",\s*"cdylib",?\s*\]'

# Copy one registry crate into .vendor/<name> with the cdylib crate-type removed.
function Install-PatchedCrate([string]$name, [string]$lockText) {
    if ($lockText -notmatch "name = `"$name`"\r?\nversion = `"([^`"]+)`"") {
        throw "$name isn't in Cargo.lock"
    }
    $version = $Matches[1]
    $target = Join-Path $vendorDir $name
    $marker = Join-Path $target '.signal-version'
    if ((Test-Path $marker) -and ((Get-Content $marker -Raw).Trim() -eq $version)) { return }
    $source = Get-ChildItem "$env:USERPROFILE\.cargo\registry\src\*\$name-$version" -Directory |
        Select-Object -First 1
    if (-not $source) { throw "$name-$version isn't in the cargo registry; run cargo fetch" }
    if (Test-Path $target) { Remove-Item $target -Recurse -Force }
    Copy-Item $source.FullName $target -Recurse
    $manifest = Join-Path $target 'Cargo.toml'
    $text = Get-Content $manifest -Raw
    $patched = [regex]::Replace($text, $crateTypePattern, 'crate-type = ["lib"]')
    if ($patched -eq $text) { throw "$name has no cdylib crate-type to patch" }
    [IO.File]::WriteAllText($manifest, $patched)
    Set-Content $marker $version
}

# PowerShell swallows a bare `--` given to a script, and the script can't tell where it was.
# Only clippy is special-cased: the separator is put back before the first lint flag (-D/-W/-A; not -F, which is cargo's --features), so
# `clippy ... -- -D warnings` works. For any other command pass a quoted separator instead,
# e.g. `test '--' --nocapture`; quoted `'--'` reaches cargo untouched.
$cargoArgs = @($args)
if ($cargoArgs[0] -eq 'clippy') {
    $lint = [array]::FindIndex($cargoArgs, [Predicate[object]] { param($a) $a -match '^-[DWA]$' })
    if ($lint -ge 0 -and $cargoArgs[$lint - 1] -ne '--') {
        $cargoArgs = @($cargoArgs[0..($lint - 1)]) + '--' + @($cargoArgs[$lint..($cargoArgs.Count - 1)])
    }
}

$backedUp = $false
if (Test-Path $lockBackup) {
    # A leftover backup means an earlier run was interrupted and Cargo.lock may still be patched.
    Write-Warning "Found a leftover Cargo.lock.orig; restoring Cargo.lock from it."
    Copy-Item $lockBackup $lockFile -Force
    Remove-Item $lockBackup -Force
}
Push-Location $crateDir
try {
    cargo fetch --locked
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    New-Item -ItemType Directory -Force $vendorDir | Out-Null
    $lockText = Get-Content $lockFile -Raw
    $configs = @()
    foreach ($name in @('iroh', 'iroh-relay')) {
        Install-PatchedCrate $name $lockText
        $path = (Join-Path $vendorDir $name) -replace '\\', '/'
        $configs += @('--config', "patch.crates-io.$name.path='$path'")
    }
    Copy-Item $lockFile $lockBackup -Force
    $backedUp = $true
    cargo @configs @cargoArgs
    $code = $LASTEXITCODE
} finally {
    if ($backedUp) {
        Copy-Item $lockBackup $lockFile -Force
        Remove-Item $lockBackup -Force  # a clean finish leaves no backup, so a leftover means an interrupted run
    }
    Pop-Location
}
exit $code
