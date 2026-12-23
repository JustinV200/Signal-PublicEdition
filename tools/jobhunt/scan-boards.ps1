# scan-boards.ps1: scans company job boards for jobs matching config.toml's roles and
# experience level (tools/jobhunt). The title, text and search words come from
# `jobhunt search-plan`; -PlanFile reads that JSON from a file instead (tests).
#
# The job run (life/areas/job-search/runbook.md, section 1) calls this at
# discovery so a hundred-plus boards never enter its context: it reads only the
# candidates file this writes. Boards come from a CSV:
#   company,ats,token,wd,site
# ats is greenhouse, ashby, lever or workday. For workday, token is the tenant,
# wd its host number (e.g. wd5) and site the career site name; the others leave
# wd and site blank. A board that fails to load is a warning, never fatal.
#
#   powershell -Command "& .\tools\jobhunt\scan-boards.ps1 -Boards boards.csv -Locations 'springfield|shelbyville','remote' [-Abroad 'canada|europe'] [-Tracker a.csv,b.csv]"
#
# Use -Command, not -File: -File passes each list as one comma-joined string.
#
# -Locations is a priority-ordered list of case-insensitive regexes; a role must
# match one, and its priority is the first one it matches (1 = best).
# -Abroad is a regex of places where remote work doesn't suit. A location naming one can't match by the
# word "remote" (that's likely remote abroad), only by a place it names, so
# "London; New York" still counts but "Dublin, Ireland (Remote)" doesn't.
# -Tracker takes CSVs with company,title (and optionally url) columns; rows
# already in them are dropped. Writes .logs/candidates-<timestamp>.csv
# (priority,posted,company,title,location,url,ats,match), sorted by priority,
# then newest posted first (undated last), and prints its path and count.
# posted is the posting date (yyyy-MM-dd, local) or blank when the board gives none.

param(
    [Parameter(Mandatory)][string]$Boards,
    [Parameter(Mandatory)][string[]]$Locations,
    [string]$Abroad = '',
    [string[]]$Tracker = @(),
    [string]$Out = (Join-Path $PSScriptRoot ('.logs\candidates-{0}.csv' -f (Get-Date -Format 'yyyy-MM-dd-HHmm'))),
    [int]$TimeoutSec = 20,
    # The graduating class searched for: next year from July on, else this year.
    [int]$GradYear = $(if ((Get-Date).Month -ge 7) { (Get-Date).Year + 1 } else { (Get-Date).Year }),
    [string]$PlanFile = ''
)

$ErrorActionPreference = 'Stop'
# Invoke-WebRequest's progress bar slows big downloads several times over in 5.1.
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$WorkdayPageSize = 20

function Get-SearchPlan {
    # The patterns and searches made from config.toml. A pattern of '' means no rule.
    if ($PlanFile) { $json = Get-Content -Raw -Encoding utf8 -LiteralPath $PlanFile }
    else {
        $uv = (Get-Command uv -ErrorAction SilentlyContinue).Source
        if (-not $uv) { $uv = Join-Path $env:USERPROFILE '.local\bin\uv.exe' }
        $json = & $uv run --project $PSScriptRoot --frozen jobhunt search-plan
        # It prints why on stderr, e.g. what isn't set up yet.
        if ($LASTEXITCODE -ne 0) { throw 'no search plan from tools/jobhunt/config.toml; nothing was searched' }
    }
    $plan = $json | ConvertFrom-Json
    foreach ($name in 'include', 'exclude', 'refuse', 'refuse_skip', 'title_level', 'text_level') {
        $plan.$name = $plan.$name.Replace('{grad_year}', "$GradYear")
    }
    $plan.searches = @($plan.searches | ForEach-Object { $_.Replace('{grad_year}', "$GradYear") })
    return $plan
}
function Invoke-Json([string]$Uri, [string]$Body) {
    # GETs (or POSTs $Body as JSON) and parses the reply as UTF-8 JSON.
    # Invoke-RestMethod in PowerShell 5.1 reads replies without a charset as
    # Latin-1, which garbles dashes and accents in titles.
    $request = @{ Uri = $Uri; TimeoutSec = $TimeoutSec; UseBasicParsing = $true }
    if ($Body) { $request += @{ Method = 'Post'; Body = $Body; ContentType = 'application/json' } }
    $response = Invoke-WebRequest @request
    return [Text.Encoding]::UTF8.GetString($response.RawContentStream.ToArray()) | ConvertFrom-Json
}

function Get-BoardJobs($Board) {
    # Returns one board's jobs as @{title; location; url; text; posted}. Throws on a
    # network or parse failure (the caller turns that into a warning).
    $token = $Board.token
    switch ($Board.ats) {
        'greenhouse' {
            $data = Invoke-Json "https://boards-api.greenhouse.io/v1/boards/$token/jobs?content=true"
            # content is HTML, itself HTML-escaped. first_published is the post
            # date; updated_at isn't used (any edit bumps it, so old roles look new).
            foreach ($job in $data.jobs) {
                @{ title = $job.title; location = $job.location.name; url = $job.absolute_url; posted = (ConvertTo-PostedDate $job.first_published)
                   text = [Net.WebUtility]::HtmlDecode([Net.WebUtility]::HtmlDecode("$($job.content)")) -replace '<[^>]+>', ' ' }
            }
        }
        'ashby' {
            $data = Invoke-Json "https://api.ashbyhq.com/posting-api/job-board/$token"
            # isRemote is unreliable; workplaceType says Remote when it is.
            foreach ($job in $data.jobs) {
                $places = @($job.location) + @($job.secondaryLocations | ForEach-Object { $_.location })
                @{ title = $job.title; location = (Join-Places $places $job.workplaceType); url = $job.jobUrl; text = $job.descriptionPlain
                   posted = (ConvertTo-PostedDate $job.publishedAt) }
            }
        }
        'lever' {
            $data = Invoke-Json "https://api.lever.co/v0/postings/${token}?mode=json"
            # The requirements sit in lists[] (HTML) and additionalPlain.
            foreach ($job in $data) {
                $places = @($job.categories.location) + @($job.categories.allLocations)
                $text = (@($job.descriptionPlain, $job.additionalPlain) + @($job.lists | ForEach-Object { $_.content })) -join ' '
                @{ title = $job.text; location = (Join-Places $places $job.workplaceType); url = $job.hostedUrl; posted = (ConvertTo-PostedDate $job.createdAt)
                   text = [Net.WebUtility]::HtmlDecode($text) -replace '<[^>]+>', ' ' }
            }
        }
        'workday' { Get-WorkdayJobs $Board }
        default { throw "unknown ats '$($Board.ats)'" }
    }
}

function Join-Places($Places, [string]$WorkplaceType) {
    # One location string: the named places, plus "Remote" when the workplace
    # type says so ("United States; Remote"). -Abroad keeps "Toronto, Canada;
    # Remote" from passing as a US remote role.
    $named = @($Places | Where-Object { $_ } | Select-Object -Unique)
    if ($WorkplaceType -match '^remote$' -and ($named -join ' ') -notmatch 'remote') { $named += 'Remote' }
    if ($named.Count) { return $named -join '; ' }
    return $WorkplaceType
}

function Get-WorkdayJobs($Board) {
    # Workday's CXS search API: one page per search term, deduped by path.
    # locationsText can be "3 Locations", so the path's first segment (the
    # primary location) is added to the location.
    $hostName = "$($Board.token).$($Board.wd).myworkdayjobs.com"
    $api = "https://$hostName/wday/cxs/$($Board.token)/$($Board.site)/jobs"
    $seen = @{}
    foreach ($term in $Plan.searches) {
        $body = @{ appliedFacets = @{}; limit = $WorkdayPageSize; offset = 0; searchText = $term } | ConvertTo-Json
        $data = Invoke-Json $api $body
        foreach ($job in $data.jobPostings) {
            if ($seen.ContainsKey($job.externalPath)) { continue }
            $seen[$job.externalPath] = $true
            $primary = ($job.externalPath -split '/')[2] -replace '-', ' '
            @{ title = $job.title; location = "$($job.locationsText); $primary"; url = "https://$hostName/$($Board.site)$($job.externalPath)"; text = ''
               posted = (ConvertTo-PostedDate $job.postedOn) }
        }
    }
}

function ConvertTo-PostedDate($Value) {
    # A board's post date as yyyy-MM-dd (local), or '' when missing or unreadable.
    # Takes an ISO date (Greenhouse, Ashby), epoch milliseconds (Lever) or
    # Workday's "Posted Today" / "Posted Yesterday" / "Posted 30+ Days Ago".
    $text = "$Value"
    if (-not $text) { return '' }
    if ($text -match '^\d{10,}$') { return [DateTimeOffset]::FromUnixTimeMilliseconds([long]$text).LocalDateTime.ToString('yyyy-MM-dd') }
    $daysAgo = if ($text -match 'today') { 0 } elseif ($text -match 'yesterday') { 1 } elseif ($text -match '(\d+)\+?\s*days?\s+ago') { [int]$Matches[1] }
    if ($null -ne $daysAgo) { return (Get-Date).AddDays(-$daysAgo).ToString('yyyy-MM-dd') }
    $parsed = [DateTimeOffset]::MinValue
    if ([DateTimeOffset]::TryParse($text, [Globalization.CultureInfo]::InvariantCulture, 'None', [ref]$parsed)) { return $parsed.LocalDateTime.ToString('yyyy-MM-dd') }
    return ''
}

function Get-MatchReason($Job) {
    # Why a job is a candidate ('title' or 'desc: <phrase>'), or $null. A text the plan
    # refuses rules a job out whatever its title says.
    if ($Plan.exclude -and $Job.title -match $Plan.exclude) { return $null }
    if ($Job.title -notmatch $Plan.include) { return $null }
    if ($Plan.refuse -and ($Job.text -replace $Plan.refuse_skip, '~') -match $Plan.refuse) { return $null }
    if (-not ($Plan.title_level -or $Plan.text_level)) { return 'title' }
    if ($Plan.title_level -and $Job.title -match $Plan.title_level) { return 'title' }
    if ($Plan.text_level -and $Job.text -match $Plan.text_level) { return "desc: $($Matches[0])" }
    return $null
}

function Get-LocationPriority([string]$Location) {
    # 1-based index of the first -Locations pattern the location matches, or 0.
    if ($Abroad -and $Location -match $Abroad) { $Location = $Location -replace 'remote', '' }
    for ($i = 0; $i -lt $Locations.Count; $i++) {
        if ($Location -match $Locations[$i]) { return $i + 1 }
    }
    return 0
}

function ConvertTo-UrlKey([string]$Url) {
    # The runbook's url key (section 1): lowercase, no trailing slash, query
    # string dropped except a gh_jid value, kept as ?gh_jid=<id> (some
    # Greenhouse boards put the job id only there).
    $lowerUrl = $Url.ToLower()
    $jobId = if ($lowerUrl -match '[?&]gh_jid=(\d+)') { '?gh_jid=' + $Matches[1] } else { '' }
    return ($lowerUrl -replace '[?#].*$', '').TrimEnd('/') + $jobId
}

function ConvertTo-NameKey([string]$Company, [string]$Title) {
    # Company + title with case, spaces and punctuation ignored.
    return (($Company + '|' + $Title).ToLower() -replace '[^\w|]|_', '')
}

function Read-TrackerKeys([string[]]$Paths) {
    # Every url key and company+title key in the tracker CSVs.
    $keys = @{}
    foreach ($path in $Paths) {
        foreach ($row in (Import-Csv $path)) {
            if ($row.url) { $keys[(ConvertTo-UrlKey $row.url)] = $true }
            $keys[(ConvertTo-NameKey $row.company $row.title)] = $true
        }
    }
    return $keys
}

function Find-Candidates($BoardRows, $Seen) {
    # Scans every board and returns the candidate rows. $Seen holds the tracker
    # keys; candidates are added to it so a job listed twice comes out once.
    $failed = 0
    $rows = foreach ($board in $BoardRows) {
        try { $jobs = @(Get-BoardJobs $board) }
        catch {
            Write-Warning "board $($board.company) ($($board.ats)/$($board.token)) failed: $($_.Exception.Message)"
            $failed++
            continue
        }
        foreach ($job in $jobs) {
            if (-not $job.url) { continue }  # nothing to apply on or dedupe by
            $priority = Get-LocationPriority $job.location
            if ($priority -eq 0) { continue }
            $reason = Get-MatchReason $job
            if (-not $reason) { continue }
            $keys = @((ConvertTo-UrlKey $job.url), (ConvertTo-NameKey $board.company $job.title))
            if ($Seen.ContainsKey($keys[0]) -or $Seen.ContainsKey($keys[1])) { continue }
            $keys | ForEach-Object { $Seen[$_] = $true }
            [pscustomobject]@{ priority = $priority; posted = $job.posted; company = $board.company; title = $job.title
                location = $job.location; url = $job.url; ats = $board.ats; match = $reason }
        }
    }
    return @{ rows = @($rows); failed = $failed }
}

# powershell -File doesn't split a,b into an array, so the patterns would
# arrive as one comma-joined string that matches nothing sensible. Refuse that
# loudly (so a lone pattern can't contain a comma; pass two or more instead).
if ($Locations.Count -eq 1 -and $Locations[0].Contains(',')) {
    throw "-Locations arrived as one string ($($Locations[0])); call the script with powershell -Command, not -File"
}
# Before any board is read, so an unset config stops here with no network call.
$Plan = Get-SearchPlan
$boardRows = @(Import-Csv $Boards | Where-Object { $_.company -and $_.ats -and $_.token })
$result = Find-Candidates $boardRows (Read-TrackerKeys $Tracker)
New-Item -ItemType Directory -Force (Split-Path $Out) | Out-Null
$header = 'priority,posted,company,title,location,url,ats,match'
# Best location tier first, then newest first; undated rows ($true sorts after $false) go last in their tier.
$order = 'priority', @{ Expression = { -not $_.posted } }, @{ Expression = 'posted'; Descending = $true }, 'company'
if ($result.rows.Count) { $result.rows | Sort-Object $order | Export-Csv $Out -NoTypeInformation -Encoding utf8 }
else { Set-Content $Out $header -Encoding utf8 }  # Export-Csv writes nothing for no rows.
"$($result.rows.Count) candidates from $($boardRows.Count) boards ($($result.failed) failed) -> $Out"
