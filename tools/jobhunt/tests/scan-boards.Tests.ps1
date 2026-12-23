# scan-boards.Tests.ps1: Pester 3 tests for scan-boards.ps1 (tools/jobhunt).
# No network: Invoke-WebRequest is mocked with fake replies in each ATS's shape.
#
#   powershell -NoProfile -Command "Invoke-Pester tools\jobhunt\tests\scan-boards.Tests.ps1"

$script = Join-Path $PSScriptRoot '..\scan-boards.ps1'
# A sample search plan (test_search_plan.py keeps it equal to sample-config.toml's).
$planFile = Join-Path $PSScriptRoot 'sample-plan.json'
# The second is an example remote pattern: US remote only, and "; " separates
# places (regression: "Remote; San Francisco, CA" was dropped). -Abroad turns
# off the remote match for the Toronto + Remote fixture.
$locations = @('springfield|shelbyville', 'remote(?![^;a-z]+(?!us\b|usa\b|united states)[a-z])')
$abroad = 'canada|toronto'

# The same jobs on every board. `need` is the requirements text: Lever puts it
# in lists[] (HTML), the others in the description. Workday has no
# description text, so only the title-based rules apply there. `age` is days
# since posting (none = the board gives no date).
$fakeJobs = @(
    @{ title = 'Software Engineer, New Grad'; location = 'Springfield, IL'; text = 'Build things.' },
    @{ title = 'Senior Software Engineer'; location = 'Springfield, IL'; text = 'New grads welcome.' },
    @{ title = 'Software Engineer, New Grad'; location = 'San Francisco, CA'; text = 'Build things.' },
    @{ title = 'Backend Engineer'; location = 'Remote; San Francisco, CA'; text = 'Great for new grads.'; age = 2 },
    @{ title = 'Platform Engineer'; location = 'Springfield, IL'; text = 'New grads apply.'; need = 'Needs 3+ years of Go.' },
    @{ title = 'Data Engineer'; location = 'Springfield, IL'; text = 'New graduates welcome.'; need = '1-3+ years of SQL.' },
    @{ title = 'Software Developer'; location = 'Springfield, IL'; text = 'New graduates welcome.'; need = '3 years of professional experience.' },
    @{ title = 'Quant Developer'; location = 'Springfield, IL'; text = 'New graduates welcome.'; need = '10+ years in markets.' },
    @{ title = 'ML Engineer'; location = 'Springfield, IL'; text = 'New graduates welcome.'; need = '0-2 years of experience.'; age = 1 },
    # A new-grad title doesn't override a body asking for 3+ years.
    @{ title = 'Infra Engineer, New Grad'; location = 'Springfield, IL'; text = 'Build things.'; need = '3+ years of Linux.'; age = 0 },
    # Title noise: "AI" alone isn't an engineering role.
    @{ title = 'AI Strategist, New Grad'; location = 'Springfield, IL'; text = 'Build things.' },
    # A named non-US place plus a Remote workplace type is not a remote match.
    @{ title = 'Software Engineer, Early Career'; location = 'Toronto, Canada'; workplace = 'Remote'; text = 'Build things.' },
    # No url (skipped, not fatal) on the boards that give one.
    @{ title = 'Software Engineer, Junior'; location = 'Springfield, IL'; text = 'Build things.'; noUrl = $true; age = 30 }
)

function New-FakeJob([string]$Ats, $Job, [int]$Index) {
    # One fake job in an ATS's shape. Greenhouse urls differ only by gh_jid, as
    # on some real boards (regression: dropping the whole query string merged them).
    $url = if ($Job.noUrl) { $null } elseif ($Ats -eq 'greenhouse') { "https://example.com/careers?gh_jid=$Index" } else { "https://example.com/$Ats/$Index" }
    $workplace = if ($Job.workplace) { $Job.workplace } else { 'OnSite' }
    $text = "$($Job.text) $($Job.need)"
    # The post date in each ATS's own format (ISO, epoch ms, Workday's text).
    $postedAt = if ($null -ne $Job.age) { [DateTimeOffset]::Now.AddDays(-$Job.age) }
    $iso = if ($postedAt) { $postedAt.ToString('o') }
    $epochMs = if ($postedAt) { $postedAt.ToUnixTimeMilliseconds() }
    $postedOn = switch ($Job.age) { $null { $null } 0 { 'Posted Today' } 30 { 'Posted 30+ Days Ago' } default { "Posted $_ Days Ago" } }
    switch ($Ats) {
        'greenhouse' { @{ title = $Job.title; location = @{ name = $Job.location }; absolute_url = $url; first_published = $iso
            content = [Net.WebUtility]::HtmlEncode("<p>$text</p>") } }
        'ashby' { @{ title = $Job.title; location = $Job.location; secondaryLocations = @(); workplaceType = $workplace
            jobUrl = $url; descriptionPlain = $text; publishedAt = $iso } }
        'lever' { @{ text = $Job.title; categories = @{ location = $Job.location; allLocations = @($Job.location) }
            workplaceType = $workplace; hostedUrl = $url; descriptionPlain = $Job.text; createdAt = $epochMs
            lists = @(@{ text = 'Requirements'; content = "<li>$($Job.need)</li>" }) } }
        'workday' { @{ title = $Job.title; locationsText = $Job.location; externalPath = "/job/$($Job.location -replace '\W', '-')/x_$Index"; postedOn = $postedOn } }
    }
}

function New-FakeReply([string]$Ats, $Jobs = $fakeJobs) {
    # $Jobs as one ATS's API reply, wrapped like an Invoke-WebRequest result.
    $i = 0
    $jobs = foreach ($job in $Jobs) { $i++; New-FakeJob $Ats $job $i }
    $reply = switch ($Ats) { 'greenhouse' { @{ jobs = @($jobs) } } 'ashby' { @{ jobs = @($jobs) } }
        'lever' { , @($jobs) } 'workday' { @{ jobPostings = @($jobs) } } }
    $bytes = [Text.Encoding]::UTF8.GetBytes((ConvertTo-Json $reply -Depth 6))
    return [pscustomobject]@{ RawContentStream = New-Object IO.MemoryStream (, $bytes) }
}

function Invoke-Scan([string]$Dir, [string]$BoardsCsv, [string[]]$Tracker = @()) {
    # Writes the boards CSV, runs the scanner and returns its candidate rows.
    # Uses the caller's $locations and $abroad (PowerShell scoping is dynamic).
    $boards = Join-Path $Dir 'boards.csv'
    Set-Content $boards ("company,ats,token,wd,site`n" + $BoardsCsv) -Encoding utf8
    $out = Join-Path $Dir 'candidates.csv'
    & $script -Boards $boards -Locations $locations -Abroad $abroad -Tracker $Tracker -Out $out -PlanFile $planFile 3>$null | Out-Null
    return @(Import-Csv $out)
}

Describe 'scan-boards.ps1' {
    Mock Invoke-WebRequest {
        if ($Uri -match 'broken') { throw 'connection refused' }
        $ats = switch -Regex ($Uri) { 'greenhouse' { 'greenhouse' } 'ashby' { 'ashby' } 'lever' { 'lever' } default { 'workday' } }
        New-FakeReply $ats
    }

    # Expected rows as written, 'priority|match|title|posted': tier 1 newest first,
    # undated last in its tier, then tier 2. Board order differs (the undated New
    # Grad role comes first), so a pass proves the sort as well as the filter.
    function Get-DaysAgo([int]$Days) { (Get-Date).AddDays(-$Days).ToString('yyyy-MM-dd') }
    $withText = @("1|desc: New graduates|ML Engineer|$(Get-DaysAgo 1)", '1|title|Software Engineer, New Grad|', "2|desc: new grads|Backend Engineer|$(Get-DaysAgo 2)")
    $cases = @(
        @{ ats = 'greenhouse'; row = 'Acme,greenhouse,acme,,'; expected = $withText },
        @{ ats = 'ashby'; row = 'Acme,ashby,acme,,'; expected = $withText },
        @{ ats = 'lever'; row = 'Acme,lever,acme,,'; expected = $withText },
        # Workday has no body text (Infra stays) and always a url (Junior stays).
        @{ ats = 'workday'; row = 'Acme,workday,acme,wd5,External'; expected = @("1|title|Infra Engineer, New Grad|$(Get-DaysAgo 0)", "1|title|Software Engineer, Junior|$(Get-DaysAgo 30)", '1|title|Software Engineer, New Grad|') }
    )
    foreach ($case in $cases) {
        It "keeps new-grad roles in the given locations, with post dates, sorted by tier then newest, on $($case.ats)" {
            $rows = Invoke-Scan $TestDrive $case.row
            @($rows | ForEach-Object { "$($_.priority)|$($_.match)|$($_.title)|$($_.posted)" }) -join ';' | Should Be ($case.expected -join ';')
        }
    }

    It 'drops jobs already in a tracker, by url or by company and title' {
        $tracker = Join-Path $TestDrive 'applications.csv'
        # One row by url (lowercase, other query values and trailing slash ignored), one by
        # company + title with case and punctuation ignored.
        Set-Content $tracker @(
            'date,company,title,location,url,ats,status,notes',
            '2026-11-01,Other,Other role,,https://EXAMPLE.com/careers/?ref=list&gh_jid=1,greenhouse,applied,',
            '2026-11-01,ACME Inc,backend engineer,,,greenhouse,applied,'
        ) -Encoding utf8
        $rows = Invoke-Scan $TestDrive 'Acme Inc,greenhouse,acme,,' @($tracker)
        @($rows | ForEach-Object title) -join ';' | Should Be 'ML Engineer'
    }

    It 'warns about a failing board and still scans the rest' {
        $rows = Invoke-Scan $TestDrive "Broken,ashby,broken,,`nAcme,lever,acme,,"
        @($rows | ForEach-Object company | Select-Object -Unique) -join ';' | Should Be 'Acme'
        $rows.Count | Should Be 3
    }

    It 'stops before reading any board when there is no search plan' {
        $oldPath = $env:PATH
        $boards = Join-Path $TestDrive 'boards.csv'
        Set-Content $boards "company,ats,token,wd,site`nAcme,lever,acme,," -Encoding utf8
        # A uv that refuses, as `jobhunt search-plan` does with nothing set.
        Set-Content (Join-Path $TestDrive 'uv.cmd') '@exit /b 1' -Encoding ascii
        $env:PATH = "$TestDrive;$env:PATH"
        try { { & $script -Boards $boards -Locations $locations -Out (Join-Path $TestDrive 'none.csv') } | Should Throw 'no search plan' }
        finally { $env:PATH = $oldPath }
        Assert-MockCalled Invoke-WebRequest -Times 0 -Exactly -Scope It
    }

    Context 'tiered location patterns' {
        # Made-up tiers, in the shape a runbook's scan command has them.
        $locations = @('springfield|remote(?![^;a-z]+(?!us\b|usa\b|united states)[a-z])', 'shelbyville|capital city', '(?<!north )ogdenville|, il\b')
        $abroad = 'canada|toronto|london|americas|ireland|france|emea|bengaluru|europe|montreal|waterloo|romania'
        # location, Ashby workplace type, expected priority (0 = dropped).
        $places = @(
            @('Remote', '', 1), @('Remote - US', '', 1), @('US Remote', '', 1), @('Remote; San Francisco, CA', '', 1),
            @('United States', 'Remote', 1), @('Springfield; London', '', 1), @('London/Springfield', '', 1),
            @('Shelbyville, IL', '', 2), @('Capital City', '', 2),
            @('3 Locations; Ogdenville', '', 3), @('Aurora, IL', '', 3),
            @('Remote - Canada', '', 0), @('Canada (Remote)', '', 0), @('London, UK - Remote', '', 0), @('Remote - Americas', '', 0),
            @('Dublin, Ireland (Remote)', '', 0), @('Paris, France - Remote', '', 0), @('EMEA - Remote', '', 0), @('Bengaluru (Remote)', '', 0),
            @('Remote; Europe', '', 0), @('Toronto, Canada', 'Remote', 0), @('Paris, France', 'Remote', 0), @('Hamburg, DE', '', 0),
            @('Montreal, QC (Remote)', '', 0), @('Remote - Waterloo, ON', '', 0), @('Bucharest, Romania; Remote', '', 0),
            @('San Francisco, CA', '', 0), @('Denver, CO', '', 0), @('United States', '', 0), @('North Ogdenville', '', 0)
        )
        $i = 0
        $jobs = foreach ($place in $places) { $i++; @{ title = "Software Engineer, New Grad $i"; location = $place[0]; workplace = $place[1]; text = 'x' } }
        Mock Invoke-WebRequest { New-FakeReply 'ashby' $jobs }

        It 'puts each location in its tier or drops it' {
            $got = @{}
            Invoke-Scan $TestDrive 'Acme,ashby,acme,,' | ForEach-Object { $got[$_.title] = [int]$_.priority }
            $i = 0
            $wrong = foreach ($place in $places) { $i++; $p = [int]$got["Software Engineer, New Grad $i"]; if ($p -ne $place[2]) { "$($place[0]) [$($place[1])]: $p" } }
            @($wrong) -join '; ' | Should Be ''
        }
    }
}
