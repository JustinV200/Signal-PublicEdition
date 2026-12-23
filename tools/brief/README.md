# brief

Puts the owner's catch-up brief (`packages/brief`, `signal_brief`) in front of Claude sessions and the owner: the `brief` MCP server, the `brief` CLI and the Claude Code `UserPromptSubmit` hook. Design: `refdocs/research/brief-me.md`, phase 1. Python 3.12, uv; depends on `mcp`, `claude-agent-sdk` (one model turn for triage), `signal_brief` and `signal_untrusted`.

State lives in `.state/` (gitignored): the brief's files (see `packages/brief/README.md`) plus `hook.log`.

## Trust

Every model-bound output is one fixed trusted line (`wording.py`) plus at most one `<untrusted_brief_content>` frame with `<` escaped (`signal_untrusted`). Titles, details and notes only ever travel inside the frame. `brief_undo` puts the undo action outside the frame and the title inside; Claude states the action and waits for the owner's yes.

## MCP server (`brief mcp`, server name `brief`)

`brief_me(kind="general")`, `brief_ack(delivery_id)`, `brief_log(kind, title, key="", detail="", undo=None, priority="normal", untrusted=False, family="", ask=None)`, `brief_resolve(key_or_ref)`, `brief_get(ref)`, `brief_undo(ref)`, `brief_stale()`, `brief_tidy(refs, action)`, `away_on(until="", note="")`, `away_off()`, `away_status()`.

- Each `brief_me` call is a delivery. It is acked only by the prompt hook, on the owner's next present prompt, by the refs Claude passed on.
- `brief_ack` acks nothing in a session and tells Claude to have the owner say "got it"; with `SIGNAL_BRIEF_SURFACE=managed` (the sessions daemon sets it) it refuses.
- Entries a session logs get `source` "session" (or "managed").
- `family` marks a recurring wait (e.g. `jobhunt:digest`): logging a wait in a family closes older open waits in it as `superseded`. `brief_undo` on a closed or stale item answers with `brief reopen <ref>`.
- **Answers.** `ask` (`{"type": "yes_no"|"done"|"text"}` `{"type": "long_text"}` (up to 1000 characters, line breaks allowed), `{"type": "date"}` (YYYY-MM-DD) or `{"type": "choice", "options": [2-6 labels]}`; any but `done` may add `"decline": true` for a "Decline to answer" button) is only for a `waiting` item. The logger comes from `SIGNAL_AGENT_ID` (the sessions daemon sets it; the model never supplies it), is stored on each wait this process logs, and is where the console sends the owner's answer. Without a running logger the answer stays on the item (`brief_get` shows `ask`, `answer`, `snoozed_until`) with a heads-up. A snoozed wait leaves the counts until it wakes.
- `brief_stale` lists stale waits (framed, no delivery). `brief_tidy(refs, "stale" | "superseded" | "duplicate")` closes or marks several under one op id.

## Prompt hook (`brief_tool.hooks.prompt`)

Per prompt, always exiting 0:

1. Away or asleep: add the away rules.
2. Stop if managed, a subagent's prompt (`agent_id`), a tag-wrapped turn (starts with `<`), or the last input came over 5 s before the hook.
3. Ack this session's unseen deliveries by the ref rule, found by id among its own hook injections and `mcp__brief__brief_me` results in `transcript_path`, counting only assistant text after each.
4. On `full`, inject the refs and titles (at most 2,000 chars) once per session and due brief, recorded as a delivery with the session id; on `one_liner`, the one-liner. A due brief never expires: it stays due until a delivery of it is acked. A session that already got it gets the one-liner instead after a 6 h gap, if there's an entry the owner hasn't been briefed on (once per gap).

`hook.log` gets the session id, decision and timing, never prompt text.

Caveat: input is system-wide, so synthetic input counts, and so does an untagged peer message that lands within 5 s of the owner typing elsewhere.

## CLI

```
brief show [--plain]             # markdown on a terminal, framed when piped (--plain: never framed, for the owner only); never acks
brief log KIND TITLE [--detail TEXT] [--priority P] [--source NAME] [--untrusted]   # one entry from a non-MCP process (sessions' full-auto log); a decision needs `--undo JSON`
brief away on [--until sunday] [--note "at the cabin"]
brief away off
brief away status [--json]
brief log ... [--family KEY]     # a recurring wait's family
brief waits [--json]            # open waits (stale and snoozed too): ref, logging agent (SIGNAL_AGENT_ID), title
brief stale [--plain]            # stale waits: untouched past the limit, not counted as needing you
brief tidy {stale,superseded,duplicate} REF [REF ...]
brief merge REF REF [REF ...] [--title-from REF]   # fold waits into one; brief revert OP splits them
brief reopen REF                 # reopen a closed or stale item
brief revert OP                  # undo a tidy, supersede, merge, cleanup or triage run by its op id
brief cleanup [--apply]          # close old copies of recurring waits (a dry run unless --apply); logs one decision whose undo is brief revert
brief triage run [--apply] [--rules-only]   # the daily tidy (a dry run unless --apply)
```

"Needs you" is the open, non-stale waits, the same count in the hook's one-liner, `brief_me`, `brief show` and the console's brief page. An open wait untouched for `[stale] after_days` (default 14) days, or marked stale, is stale: listed apart and not counted. Copy `brief.example.toml` to `brief.toml` (gitignored) to change it (1-365).

`away status --json` prints `{"state": "here" | "away" | "asleep", "away_mode", "ends_at", "end_given"}` for other tools (the scheduler's away checks). `state` is asleep whenever sleep mode is on; `away_mode` says whether away mode itself is on. The owner's note is left out, since it would reach a model unframed.

There's no CLI ack: only a surface that knows the owner saw a brief may ack it.

## Triage

`brief triage run --apply` is the scheduler's daily tidy (the `brief-triage` allowed command). Rules close exact duplicates and recurring copies; one tool-less Haiku turn (Claude Agent SDK: no tools, no MCP, no settings, one turn, `ANTHROPIC_API_KEY` hidden so it never bills the API) may propose merging waits that ask for the same thing and marking finished waits stale. The model sees only open, non-stale, unprotected waits, inside one `<untrusted_brief_content>` frame; code reads its JSON through `parse_proposals`, which keeps only refs from that pool. Never touched, by rules or model: security, permissions, money, sends, deletes, urgent or high priority, and any deadline within 48 hours or past. Everything lands under one op plus one "Brief triage trimmed N" decision whose undo (`brief revert <op>`) reverts the run. The model step runs only when `usage check --json --refresh` says go (`usage_gate.py`, fails closed); a pause, a missing usage tool, a model error or garbage gives a rules-only run, still exit 0. stdout holds refs and counts only.

## Setup

1. `setup sync brief` (from the repo root).
2. `.mcp.json` gets `"brief": {"command": "uv", "args": ["run", "--env-file", ".env", "--project", "tools/brief", "--frozen", "brief", "mcp"]}`. It must not set `SIGNAL_BRIEF_SURFACE`.
3. `.claude/settings.local.json` gets the hook (exec form; `-I` keeps a stray `json.py` in the cwd off `sys.path`):
   ```json
   "UserPromptSubmit": [
     {
       "hooks": [
         {
           "type": "command",
           "command": "C:/src/Signal/tools/brief/.venv/Scripts/python.exe",
           "args": ["-I", "-m", "brief_tool.hooks.prompt"],
           "timeout": 10
         }
       ]
     }
   ]
   ```

## Layout

`src/brief_tool/`: `cli.py`, `waits_cli.py`, `upkeep_cli.py` (stale, tidy, merge, reopen, revert, cleanup), `upkeep_views.py` (their shared answers), `undo_actions.py`, `surface.py` (`SIGNAL_BRIEF_SURFACE`), `wording.py` (trusted text), `mcp_server/`, `hooks/` and `triage/`, each with a README.

## Tests

`uv run --frozen --no-sync pytest`: the hook's presence gating (with the 5 s caveat), once-per-session injection, acks from transcripts (only from `brief_me`'s own results), away rules and a log free of prompt text; the MCP tools' framing, undo and managed refusal. The triage tests use a fake model and gate (the rule close, the frame, each fallback, the gate failing closed, the API key hidden).
