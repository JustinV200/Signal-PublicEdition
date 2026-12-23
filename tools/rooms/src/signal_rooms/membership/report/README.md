# membership/report

After a join completes, each member sends every other member a small report (spec 7.7,
steps 4 to 6).

## What is sent

- Active Signal tools, each marked `shared` when our mode in the room is `secure` or `full_trust`
  and either room full auto is on or a tool pick starts with `mcp__<tool id>__`.
- The computer: OS, CPU, cores, RAM, GPUs and VRAM, disk size and free space (10 GB steps).
- Claude plan name and 5-hour and weekly headroom (5% steps). Never the email or organisation.
- Skill and MCP server names.
- `opt_in`: files (base name and size only), information (typed text) and own scripts and tools,
  each only when ticked for that room. Nothing is scanned.

Unknown values are `null`. Caps are in `schema.py`; a whole report is at most 64 KiB. Over that,
skill names and then MCP server names are trimmed, so an untick can always be sent. A change
that shares more than then fits is refused; if content saved earlier stops fitting, all of
`opt_in` is left out. `/report/mine` then has `report.opt_in == {}` while `opt_in.ticked` isn't
empty, and the console should say "too big, not being shared".
Skill and MCP names holding `/`, `\` or `@` are never sent.

## What belongs to which membership

Ticks, typed content and received reports belong to one membership. They go exactly when that
membership ends: our own stored leave (even one the rules refused: we did leave), or a kick of us
that the rules placed. A kick the rules refused never touches them. A received report also ends
with its sender's membership. A report is due again whenever either side's membership changed.

`sharing.membership_of(room, *keys)` is the one place that decides this. It names the current
memberships of `keys`; everything kept carries that name and is deleted for good once the name
differs:

- `report_optin.json` carries ours. Nothing old comes back, even if a late log entry voids the
  kick. A kick placed and voided between two passes (5 s) goes unnoticed and changes nothing.
- A received report, and the mark of what we sent a peer, carry the name for us and that peer.

Declining a request that is still pending signs nothing we count here and leaves the room
`pending`, so a pass also drops the ticks while the join record says `withdrawn`.

## When

Sent as the rpc method `join_report`, to each online member. The gate, checked right before every
send: the rooms index says `member` and content is open. So nothing goes while joining, or while
the room asks us to look again (`confirm_again`).

- At once (the next 5 s pass): the first report in a membership, and any change of the ticks or
  opt-in content.
- Once more after 2 minutes: a peer whose log was behind drops the first one when it catches up.
- Hourly, changed or not: everything else, and a peer that lost its copy.
- After 60 s: a failed send, then twice as long after each further one, up to an hour. An answer
  or a membership change starts over. A tick change doesn't sit out the longer wait: it goes 60 s
  after the failure and starts the doubling again.
  A receiver takes one report per member per room per minute.

A new report replaces the old one whole. Facts are collected on a separate thread, so a slow
collection delays no send or cleanup; nothing goes until the first one ends. A collection that
fails keeps the old facts (empty ones at first).

The report is unsigned: its author is the key of the authenticated link it arrived on.

## Replies

`/report/mine` and `/report/list` refuse a room that sync hasn't opened ("isn't ready yet"), and
`mine` also refuses when the saved ticks can't be read. So in a reply:

- `opt_in` is what is really ticked.
- `report: null` only means this PC's facts are still being collected.
- `reports: []` means the room is open and we hold no reports.

Sending doesn't refuse: while the ticks can't be read it shares nothing ticked.

A room whose log folder can't be read keeps refusing until that's fixed. A damaged ticks file (bad
JSON or fields) isn't refused: nothing is ticked and nothing ticked is sent, and the next save
replaces the file.

## Files on disk (owner-only)

- `<state>/rooms/<room>/report_optin.json`: our ticks and content (unticked content stays here).
- `<state>/rooms/<room>/reports/<key>.json`: one member's latest report, deleted when they leave.

Both go when the room is removed, ended or forgotten, and when their membership ends (above).

## API and dependencies

`ReportService`, `ReportError`, `METHOD`. Depends on membership.join (deps, `call_rpc`, names),
sync, content (`LogView`), store, choices (our tool settings), checks, identity and owner_only. Runs `setup status`, `usage check`,
`claude auth status` and `nvidia-smi` through `collect/`: from the tool's own `.venv` script
(unsynced means unknown), programs from absolute PATH entries only, always in the repo folder,
and a hung command is killed with its whole process tree (a grandchild whose parent has already
exited isn't found by that kill).

U48: DMs send no join report, so skip DM rooms in `ReportService.tick`.
