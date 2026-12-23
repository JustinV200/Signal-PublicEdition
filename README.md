# Signal

Signal is a personal assistant system for Claude Code that runs on your own PC, built for Windows and Linux. It gives Claude local tools: a gated web browser, Gmail and Calendar, a daily mail digest, a password vault, a catch-up brief for when you're away, background Claude sessions, a task console, spoken notifications and music control, a projector whiteboard, a sleep mode that darkens screens and lights, and a job-application runner, plus rules that have one agent plan the work, hand it to helper agents, and get every result checked by a fresh reviewer. You pick only the tools you want, and setup installs and checks each one for you and opens the sign-ins it needs.

## What you can do with it

Once the tools are set up you just ask Claude for things, like these.

- "Any mail from my landlord this week?"
- "Add the dentist Thursday at 3"
- "Start a session in my website repo to fix the footer"
- "Draw a sequence diagram of the login flow" (on the whiteboard)
- "Sleep mode until 7"

Claude can draft mail on its own but sending it needs you to click Allow, and the browser asks before purchases, sends and deletes. You can turn either of those off in settings.

## What you need

- Windows 11, or Linux. Linux here means tested on Arch with Hyprland.
- [uv](https://docs.astral.sh/uv/) (it brings Python with it) and [Claude Code](https://docs.anthropic.com/en/docs/claude-code).
- Microsoft Edge for the console and the browser tool, and [Node.js LTS](https://nodejs.org) for the console's web page. On Linux the console and the browser tool also work with Chromium, Chrome or Brave.
- A Google Cloud project if you want Gmail or Calendar. Setup walks you through it, it takes about 15 minutes.

Some tools need special things, so skip them if you don't have these.

- The whiteboard needs a projector, a webcam and a real whiteboard.
- Text messages needs an Android phone with Google Messages, and you build its engine from source with Go.
- KeyForge needs your own trained model, none is included.
- The job-application runner needs your own resume and profile, and you tell it your field, roles, experience level, places and job sources. The ready-made source lists are mostly US tech, for anything else it searches the web and the job sites you name.
- An NVIDIA GPU is optional. Voice and the analysis chamber use it if you have one. The analysis chamber downloads the large GPU build of PyTorch either way.
- Spotify search and queue need Spotify Premium.

Agents can also run on local models or Codex. Both are off by default and Linux only. Local models need OpenCode and a local model server, and Codex needs its own CLI.

## Install

```
git clone https://github.com/JustinV200/Signal-PublicEdition
cd Signal-PublicEdition
```

Then on Windows run `.\setup.cmd` (or double-click it), and on Linux run `./setup.sh`.

This opens the setup window, a wizard in the Signal console that runs each step with a button and shows its output live. Add `--no-ui` to stay in the terminal. You can also open Claude Code in this folder and say "set up". If you stop partway, run it again and it carries on where you left off.

Updates show up in the console's Updates card, or run `uv run --project tools/console --frozen --no-sync console update check` from the repo root.

## Tools

Each tool is its own project under `tools/` with its own README, and you only set up the ones you pick.

### Core

- [setup](tools/setup/README.md) is the first-run setup behind `setup.cmd`, `/setup` and the console's setup window.
- [console](tools/console/README.md) is a local web page where you talk to your main Claude session and watch what its agents are doing. It can only be reached from your own PC unless you turn on phone access. Its chat goes through the sessions tool, so pick that one too.
- [brief](tools/brief/README.md) keeps track of what happened while you were gone. Say "brief me" when you're back. In away mode sessions keep going without you.
- [usage](tools/usage/README.md) keeps track of your Claude 5-hour and weekly usage.
- [contextmeter](tools/contextmeter/README.md) tells each agent how full its context is, so it knows when to hand off.
- [agentguard](tools/agentguard/README.md) stops a subagent from starting without a model picked.
- [backup](tools/backup/README.md) makes a nightly encrypted copy of your notes, settings and unpushed code to a second drive or Proton Drive.

### Everyday

- [browser](tools/browser/README.md) lets Claude drive its own browser profile on sites you allow. Logins come from the vault, so Claude never sees the password.
- [vault](tools/vault/README.md) is a local password vault that fills logins for the browser. It unlocks with Windows Hello, or a passphrase on Linux.
- [mail](tools/mail/README.md) lets Claude search, read and draft mail in your Google accounts.
- [calendar](tools/calendar/README.md) reads your Google Calendar and lets Claude add events. Changing an event it didn't add asks you first unless you turn that off. Set up mail before it.
- [mail-digest](tools/mail-digest/README.md) reads your new mail every morning, speaks what matters and emails you a short digest. It needs mail and Voice.
- [scheduler](tools/scheduler/README.md) runs things at a set time or when something happens. It needs sessions.
- [fleet](tools/fleet/README.md) moves your install to a new PC over Tailscale.
- [rcs](tools/rcs/README.md) (text messages) keeps a local archive of your phone's texts that Claude can search. It uses an unofficial Google Messages client, so read its README first.

### Hardware

- [audiohub](tools/audiohub/README.md) (Voice) does voice chat with Claude, spoken notifications from your agents and music control.
- [whiteboard](tools/whiteboard/README.md) lets Claude see what you write on a real whiteboard and project diagrams and notes next to it.
- [sleepmode](tools/sleepmode/README.md) darkens your screens while the PC and agents keep running. Turning RGB lights off is optional and needs OpenRGB.
- [glasses](tools/glasses/README.md) is an Android app for the console's phone page and for using your phone and a Bluetooth headset or glasses as the mic. It connects over Tailscale.

### Extras

- [sessions](tools/sessions/README.md) starts and drives background Claude Code sessions in your other git repos.
- [rooms](tools/rooms/README.md) is a private link to other people's Signal installs, so you can chat, share files and have agents ask each other about code.
- [analysis-chamber](tools/analysis-chamber/README.md) takes a question, drafts a plan for you to check, then does the analysis and has a fresh critic check it. It runs its own Claude with permission checks off.
- [jobhunt](tools/jobhunt/README.md) applies to matching jobs on a schedule using your profile and resume. Its scheduled run has permission checks off, so read its README before turning it on.
- [trading-desk](tools/trading-desk/README.md) trades a fixed pot of money on Alpaca. Every account starts on paper, and it hasn't run unattended for a full market day yet.
- [keyforge](tools/keyforge/README.md) turns text into human-like keystroke timings.

There are also skills you can call from Claude Code. [council](.claude/skills/council/SKILL.md) debates a question, [zerg](.claude/skills/zerg/SKILL.md) splits one job across a bunch of agents, [scope](.claude/skills/scope/SKILL.md) interviews you about a new project, [make-skill](.claude/skills/make-skill/SKILL.md) builds a new skill with you and [copytone](.claude/skills/copytone/SKILL.md) writes in your own style from your samples.

## Read more

- [GUIDE.md](GUIDE.md) covers how it all fits together and what to say to use each tool.
- [SETUP.md](SETUP.md) covers what setup does, changing settings later and removing a tool.
- [AGENTS.md](AGENTS.md) has the rules every agent working in this repo follows.
- [life/README.md](life/README.md) explains the optional folder for your own notes and plans.

Some comments and tool docs cite things like "spec 7.2" or "plan D4". Those are design notes that aren't published, you can ignore them.

## License

PolyForm Noncommercial License 1.0.0, free for personal and individual use. See [LICENSE](LICENSE). Commercial use needs a separate license, so contact the owner through GitHub (see [COMMERCIAL.md](COMMERCIAL.md)). Some dependencies carry their own licences, such as sleepmode's `openrgb-python` (GPL-3.0), which is installed from PyPI and not bundled.
