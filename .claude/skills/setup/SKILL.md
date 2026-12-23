---
name: setup
description: Set up Signal or one of its tools (opening the setup window), and give the guided tour. Use when nothing is set up yet (`setup status` shows most tools as not set up), or the user says "setup", "set up", "get started", "first run", "/setup", "setup <tool>", "add <tool>", "remove <tool>", "change <tool> settings", "tour", "how does this work", or "explain <tool>".
summary: Opens the setup window to add, change or remove Signal's tools, and gives a guided tour.
argument-hint: [tool id, "tour", "--no-ui", or blank for the full setup]
---

# setup

You run Signal's setup for the user by calling the deterministic `setup` CLI in `tools/setup`. The CLI does every step; you only reason when a step fails. Run every command from the repo root as:

```
uv run --project tools/setup --frozen --quiet setup <command>
```

(Shown below as `setup <command>`.) If `uv` is missing, give the user the install line from `setup.ps1` and stop.

Request: $ARGUMENTS

## Hard rules

- Never ask for or accept a password, token, API key, OAuth code, Duo code or client secret in chat. Steps that need one are marked `"terminal": true` in `setup list`; tell the user to run `.\setup.cmd step <tool> <step>` (Windows) or `./setup.sh step <tool> <step>` in their own terminal (it runs just that step, with no wiring), then continue when they say it's done; `setup list` shows whether it worked. Email addresses, hostnames and folder paths aren't secrets and can be asked in chat.
- Every tool and every optional step is skippable. Never push a tool on the user. A skipped tool gets no config, MCP server, permissions, hooks or scheduled task.
- Never set a permission mode or `bypassPermissions`. Only `setup wire --yes` writes Claude Code settings, and only after the user has seen `setup plan` and said yes once.
- Windows-only tools (`supported_here: false` in `setup list`) can't be set up on Linux: say so and move on.

## The setup window (default)

Unless the request says `--no-ui`, "in chat" or "in the terminal", or asks for the tour or a settings change, open the window first:

```
uv run --project tools/setup --frozen --quiet setup ui [<tool>]
```

It installs and builds the console if needed (long the first time), then opens the console's Setup tab: a wizard that runs these same commands from buttons, shows their output live, and resumes from `.setup/progress.json`. On exit 0, tell the user the setup window is open, that every tool and optional step can be skipped there, and that a failed step has a **Hand to Claude** button that sends the error to main (Signal's orchestrator agent, through the sessions daemon) in the console's Chat, which fixes it as in step 5 and tells them to retry. Then stop; don't run the steps in chat as well. On exit 1 (a missing program such as Node.js, or a failed build), say why in one line and carry on with the full setup below in chat.

## Full setup (in chat)

1. Show the intro: the text of `tools/setup/src/signal_setup/data/intro.txt`.
2. `setup prereqs` and tell the user what's missing, with the links it gives.
3. `setup list`. Show the tools as a short checklist: name, one-line description, platform label (`Windows` or `Windows + Linux`), status (for a tool with `detected: true`, `done, found already set up`: it was set up by hand, works as it is, and needs no picking). Ask which they want. Mention `needs` (calendar and mail-digest build on mail; mail-digest also on audiohub; jobhunt on browser).
4. `setup choose <id,id,...>` with their picks, then `setup auto`: it runs every pick's automatic steps (required `run`/`copy` steps that need nobody: not terminal, not a browser sign-in) in one go, asks nothing, never wires, and ends with JSON naming where each tool stopped (`stopped`; exit 1 a step failed, 2 none of the named tools is picked, 3 a step needs the user). Then carry on with step 5 from those stops.
5. For each chosen tool, for each step in order whose status isn't `done`:
   - Optional step: ask (one line, say the default). If they decline, `setup mark <tool> <step> skipped`.
   - `confirm` step (e.g. browser auto-approve, default yes): ask the question as written, then `setup apply <tool> <step> --answer yes|no`. For the browser, say that its own purchase, send and delete confirmations stay on either way.
   - `choice` step (e.g. the console's theme and High contrast): offer its `options` (labels), saying the `default_option`, then `setup apply <tool> <step> --value <value>` (no value takes the default). A later run step uses the pick.
   - `run`/`copy` step: `setup apply <tool> <step>`. Long installs are normal.
   - `manual` step: relay the text (and open the linked doc if they want details), wait until they say it's done, then `setup mark <tool> <step> done`.
   - `email` step: ask for the address in chat, then `setup apply <tool> <step> --value <address>`. It writes the address into the mail tool's `SELF_ADDRESS` and the calendar's `OWNER_EMAIL` constants (source constants on purpose, so nothing at runtime can redirect them).
   - `env` step without `terminal`: ask the value, `setup apply ... --value <value>`.
   - `terminal` step: see the hard rules.
   - `samples` step: see "copytone samples" below.
   - `settings` step: `setup apply <tool> <step>` creates the config files from their examples. Then `setup config <tool> --list`; for every `basic` setting and every row with `is_placeholder: true`, ask the user in chat (show the description, hint and current value; they can keep it), then `setup config <tool> --set id=value` (repeat `--set` for several). Offer the `advanced` ones in one question (default no). The step is done only when `placeholders_left` is empty; never invent a value or pass a placeholder (example.edu/example.com hosts, YOUR_..., <...>, TODO(...)). For the mail-digest `checker` step, the hosts are the user's school's LMS and SSO hosts.
   - Exit code 1 means the step failed: read the messages, diagnose (missing program, network, a file the user still has to place), fix what you can without secrets, and retry. Exit code 3 means it needs input or the user's terminal.
6. `setup plan`. Show the summary verbatim and ask once: "Add to Claude Code?" On yes, `setup wire --yes`; on no, stop (progress is kept).
7. `setup verify` and report each tool as OK or the problem (placeholders left count as a problem: fix them with `setup config`; a failed check that printed no summary line also has `output`, its last output line, to diagnose from). Tell the user to restart Claude Code or run `/mcp` to load new MCP servers.
8. Offer the tour (default no).

`setup <tool>` from the user: open the window at that tool (`setup ui <tool>`), or in chat do step 5 for that one tool (offering to redo finished steps), then 6 and 7. "Remove <tool>": `setup choose` with the tool left out, then 6. That takes out only what setup itself added for it (`.setup/ledger.json` lists it). Setup never removes entries made by hand, so for a tool set up by hand (`detected` in `setup list`, or still in Claude Code after 6) name the entries for the user to delete themselves: its server under `mcpServers` in `.mcp.json`, and its `mcp__<server>` rules under `permissions.allow`, its name in `enabledMcpjsonServers` and its hooks under `hooks` in `.claude/settings.local.json`. "Change <tool>'s settings": `setup config <tool> --list`, ask, `--set`. The context-handoff threshold in AGENTS.md is the `agents` tool's setting: `setup config agents --set context-handoff-percent=<30-90>` (lower hands off sooner, with fresher context but more handoffs).

"Turn <tool>'s startup on/off" (at logon or its schedule): `setup autostart` lists each tool's scheduled task as JSON; `setup autostart <tool> on|off` enables or disables it (off keeps the task and a running process unless `--stop`; on registers a missing one, starting it now only with `--start`).

## copytone samples

Goal: 5 to 15 of the user's own writing samples across emails, longer writing and casual messages. Show the running count after each addition (`setup samples count`). Offer, in any combination:
- Files or folders (.docx, .pdf, .txt, .md, code): `setup samples files <path> [<path>...] --kind email|writing|message|code`.
- Pasted text: they paste it in chat; save it to a file in your scratchpad and run `setup samples paste --kind <kind> < <that file>`.
- Their own sent mail (only once the mail tool is done): `setup samples mail`. Show the numbered list (subject plus the first line), let them deselect, then `setup samples keep <n> <n> ...`. Only their own text is kept; quoted replies are cut.

When they're done (or skip), `setup mark copytone samples done` (or `skipped`). Then run the voice test from the copytone skill (`.claude/skills/copytone/SKILL.md`, "Voice test") and `setup mark copytone voice-test done`.

## Tour

`GUIDE.md` is the tour. Give it a section at a time (the `## ` headings), shortest useful version first, and ask whether to go on. For "explain <tool>", give just the matching section, then the tool's own README if they want more. In a terminal, `setup tour [topic]` shows the same thing. The setup window's Tour screen has the same sections plus a walk through the console's own views.
