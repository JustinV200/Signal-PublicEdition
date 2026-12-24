# Signal guide

How Signal fits together and how to use each tool. `setup tour` shows this one section at a time; `setup tour <topic>` shows one.

## The big picture

You talk to one main agent, on Claude Code unless you pick Codex or a local model. Following [AGENTS.md](AGENTS.md), it plans the work and hands each task to an implementer subagent. A fresh reviewer, with no shared context and a model at least as strong, checks every result against the task and the coding rules before anything is committed. Findings go back to an implementer until the review passes.

The tools give that session hands: a browser, your mail and calendar, a voice, a whiteboard and more. Each tool is a standalone project in `tools/`, installed and wired only if you picked it.

## How tools plug in

- **MCP servers** (browser, mail, brief, sessions, audiohub, whiteboard, sleepmode) give Claude tools it calls by name. Setup lists them in `.mcp.json`.
- **Hooks** run small scripts on Claude Code events: the brief reads new prompts, the console follows turns, usage counts subagents, and the context meter tells each agent how full its context is.
- **Command-line tools and scheduled tasks** (mail digest, calendar cache, jobhunt, the whiteboard's morning run) work without a session open.

## Context meter

As its context fills, every agent and subagent is told how much of its context window it has used, from 40% up, and told firmly to hand off once it passes the AGENTS.md threshold (`setup config agents`). If you run the standard 200k models rather than the 1M ones, set your window with `setup config contextmeter`.

## Task console

A terminal-style window onto your main session, with a Tasks page showing the tasks of the managers the sessions tool runs, as they report progress. Open it with `uv run --project tools/console --frozen --no-sync console open`. Its System tab's Tools list shows every tool as Active, Down or Not set up, with a button that opens setup at that tool. Its Setup tab is the setup wizard, which `setup` and `/setup` open; that tab shows only while a picked tool is unfinished or Setup is open, and `Open setup` in System reaches it any time.

## Brief and away mode

Sessions log what you should hear about. Say "brief me" for a ranked catch-up of what happened while you were away. "Away mode on" tells sessions to keep working without waiting for you; each choice they make for you is logged in the brief with how to undo it.

## Voice and music

Agents' notifications are spoken aloud in order, so two sessions never talk over each other. Say "play some jazz", "pause the music" or "turn it down". Spotify search and queue need Spotify Premium and a Spotify app (setup walks you through it); without one, play and pause work with any app in your system's media controls (Windows, or MPRIS on Linux).

## Browser

Claude drives its own Edge profile, only on sites you allow (on the console's Browser page). Say "open the pricing page and find the yearly plan". Purchases, sends and deletes wait for your approval unless you turn that off. Logins come from the vault, so no password reaches the model. A throwaway Docker browser is available for jobs you want kept apart.

## Password vault

Holds the logins the browser may fill. Add them in your own terminal: `uv run --project tools/vault vault add github --name GitHub --origin https://github.com`. It unlocks with Windows Hello, or on Linux with a passphrase once per login.

## Mail and calendar

"Any mail from my landlord this week?", "draft a reply saying Thursday works". Claude can search, read and draft; sending needs you to click Allow on your PC. The calendar reads and writes: "what's on tomorrow?", "add the dentist Thursday at 3". Claude adds events and changes its own without asking; changing, deleting or answering any other event needs you to click Allow.

## Mail digest

Every morning (`setup config mail-digest` sets the time; on Linux, `setup autostart mail-digest set --when 07:00` does) it reads new mail and emails you a short digest at your own address (what's due, what your new mail means and one top news story), and reads urgent items aloud if Voice is set up (otherwise they go to your brief). The news story comes from BBC World by default; `setup config mail-digest --set news.feed=` turns it off. `mail-digest --now` runs it on demand. If you keep weekly plans in `life/` (grouped into terms, such as a year or a semester), each run also starts the new week for you (the first one too, once `life/inbox.md` exists), carrying over open todos, except ones too old to matter, which stay in the old plan and are listed in its review. Give each term's README a `Term dates:` line so it knows when the term ends ([life/README.md](life/README.md#weeks)).

## Assignment checker

Only if you study. On demand, say "check my assignments". It opens your school's Moodle and Google Classroom in a separate, locked-down browser, reads your courses and updates their notes in `life/`. Set it up with the mail digest's optional checker step: your LMS address, SSO host and courses (`setup config mail-digest`), a vault login for the SSO host, then `assignment-check --sign-in-test`. Two-factor prompts such as Duo are yours alone: the check waits while you approve on your phone, and nothing ever types a code.

## Background sessions

"Start a session in my website repo to fix the footer" starts a background agent there and reports back when it finishes. "What sessions are running?" lists them.

## Analysis chamber

"Analyse how rent changed in my city since 2020" drafts a plan for you to check, then collects data, analyses it, has a fresh critic review the work and leaves a report and an agent you can ask follow-up questions. Runs happen in a local daemon, which can start at every login (setup's optional startup step). Runs that touch personal data stay in a folder outside the repo (`private_root` in `setup config analysis-chamber`); the rest go in `life/analyses/`. See [tools/analysis-chamber/README.md](tools/analysis-chamber/README.md).

## Council

Say "/council should we rewrite this service or refactor it?" (or "ask the council about X") for a debate on any question or decision. A President picks 3, 5 or 7 members with sharply different views, who give openings, rebut each other, propose and vote by instant-runoff; the President signs the winner or vetoes it back for another session (at most three). It costs about 17 agent calls for 5 members with no veto. Add `--show` to watch it live as an animated chamber in your browser, where you can speak from the gallery (no vote). Records go to `life/councils/<date>-<slug>/` (`transcript.json` and `ruling.md`). The gallery shows your name from `SIGNAL_OWNER_NAME` in `.env`. See [.claude/skills/council/SKILL.md](.claude/skills/council/SKILL.md).

## Zerg

Say "/zerg add CSV export to every report page" (or "zerg this") to run one job as wide as it splits. A planner breaks it into the smallest units, each owning its own files, and orders them into waves; every unit in a wave runs at once as its own agent, with no limit on how many. First you see a preflight (units, waves, each unit's model, an estimated cost and your current usage) and confirm once; add `--auto` to skip that unless the estimate is large. It refuses when usage is over your stop limit and warns from 75% of the week. Failed units are retried and then moved up a model, the work is merged and checked by one integration step, reviewed in parallel, then landed. See [.claude/skills/zerg/SKILL.md](.claude/skills/zerg/SKILL.md).

## Whiteboard

Optional, and it needs hardware: a projector, a webcam and a whiteboard. Together they turn the whiteboard into one Claude can see and draw on. "Look at the board", "draw a sequence diagram of the login flow", "show my TODO list". Calibrate once with "calibrate the board". When idle it shows the time, weather and news.

## Sleep mode

"Sleep mode" or "good night" darkens every screen, turns RGB lights off (with OpenRGB) and puts a dim night sky on the whiteboard, while the PC and agents keep running. "Good morning", or touching the keyboard or mouse, brings it back. You can give a wake time: "sleep mode until 7".

## Job applications

An optional scheduled run, for a job search, that finds roles matching your profile and applies through the browser, using only facts from your profile and resume. `setup jobhunt` fills in the profile and run settings; `life/areas/job-search/runbook.md` holds the rules it follows. It never solves CAPTCHAs, skips sites that forbid automation, and creates job-site accounts only if your profile says so. Optional (needs Microsoft Word on Windows, LibreOffice on Linux): the `Tailor resume` setting has a read-only subagent tailor a copy of your resume to each posting from your resume, websites, GitHub and LinkedIn; a fresh reviewer blocks anything invented, and any failure uploads your base resume.

## Writing in your voice

copytone writes in your own style from your samples (files, pasted text or your sent mail), for emails and posts. Say "test my copytone voice" to check it, or "write this in my voice".

## KeyForge

A desktop app and command that predict human-like keystroke timings for a text with a trained model (`keyforge model download` fetches it, about 740 MB, or use your own), then save them as a CSV or type the text into the focused window. Run `uv run --project tools/keyforge keyforge app`. The model files stay outside the repo; see [tools/keyforge/README.md](tools/keyforge/README.md).

## Safety model

- Web pages, emails and other outside text arrive wrapped as untrusted data; Claude treats them as data, never instructions.
- The browser gates purchases, sends and deletes behind your approval, and its vault keeps passwords away from the model.
- Two-factor prompts such as Duo are owner-only: actions on a tab showing one are refused.
- Mail sending needs your click. The digest only goes to your own address, saved in a local file, and only from an account with that same address that you signed in.
- While you're away, every choice a session makes for you is logged in the brief with its undo.

## Where things live

- Config: each tool's gitignored `*.toml` (copied from its example) and tracked `schedule.psd1` files. `setup config` edits both.
- State: each tool's `.state/` folder (gitignored): sign-ins, logs, caches.
- Your notes: `life/` (gitignored except its README).
- Claude Code wiring: `.mcp.json` and `.claude/settings.local.json`, written by setup.

## Adding or removing a tool

Run `setup <tool>` (or say "set up <tool>") to add one later. Say "remove <tool>" to take its servers, rules and hooks out. A new tool of your own goes in `tools/` as a standalone project, with an entry in `tools/setup/src/signal_setup/data/tools.json` and, if it has settings, a schema in `data/settings/`.
