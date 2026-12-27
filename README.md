# Signal

Signal is a personal assistant that runs AI agents on your own PC, on Windows or Linux. The agents can run on Claude, OpenAI's Codex or local models, and support for more is planned. It has local tools for things like your mail, calendar, browser and music, plus a local web page where you talk to one main agent that can hand work to others. You pick only the tools you want, and setup installs and checks each one.

## What you can do with it

Once the tools are set up, just ask. For example:

- "Any mail from my landlord this week?"
- "Add the dentist Thursday at 3"
- "Start a session in my website repo to fix the footer"
- "Every weekday at 8, brief me"
- "Sleep mode until 7"

You can also set up named managers in the console under Settings > Named managers. Each has its own model, folder and starting instructions, and keeps one conversation going. To get a second opinion on something, right-click an agent, schedule or health check and copy its context, then paste it to another agent.

For bigger coding jobs, the agents follow rules where one plans the work, others build it and a fresh reviewer checks each result.

## Which AI it works with

You can mix these and pick the model for each agent in the console.

| AI | Where it stands |
|---|---|
| Claude, through Claude Code | Works on Windows and Linux. It's the most tested, and setup still needs it for now |
| Codex, from OpenAI | Works on Linux. New and lightly tested |
| Local models, through OpenCode | Works on Linux with LM Studio, Ollama or llama.cpp. New and lightly tested |
| Gemini CLI, Cursor and GitHub Copilot | Planned |

Codex and local models are off until you turn them on. See [how to set them up](#local-models-codex-and-private-mode). They can run the main agent and its managers and work on code, but tools like mail, calendar and browser mostly need a Claude agent for now. The goal is that you can run all of Signal without a Claude plan, but it isn't there yet.

## What you need

- **Windows 11 or Linux.** The Linux version is built for Arch with Hyprland, so other setups may need some fixing.
- **[Claude Code](https://code.claude.com/docs/en/setup)**, signed in with a paid Claude plan or an API key. Setup needs it even if you plan to run agents on Codex or local models. With an API key, the usage tool has no plan limits to show.
- **[Git](https://git-scm.com)** 2.38 or newer.
- **[uv](https://docs.astral.sh/uv/getting-started/installation/)**, which installs Python 3.12 for you.
- **[Node.js LTS](https://nodejs.org) and a browser** for the console, Signal's local web page. Use Microsoft Edge on Windows, or Edge, Chromium, Chrome or Brave on Linux.

The rest depends on which tools you pick. Gmail and Calendar need a free Google Cloud project. That takes about 15 minutes and setup walks you through it. An NVIDIA GPU is optional and speeds up voice.

## Install

Windows, in PowerShell:

```powershell
git clone https://github.com/JustinV200/Signal-PublicEdition
cd Signal-PublicEdition
.\setup.cmd
```

Linux:

```bash
git clone https://github.com/JustinV200/Signal-PublicEdition
cd Signal-PublicEdition
./setup.sh
```

Add `--no-ui` to do it all in the terminal instead.

## What happens first

1. Setup checks for missing programs, builds the console and opens it on the setup page. If it can't open the window it says why and carries on in the terminal.
2. You pick tools from a list that shows what each one costs you in time, accounts or hardware. The console, sessions, brief and usage make a good small start, and the console's chat needs sessions.
3. Setup installs your picks and stops at the steps that need you, like a sign-in.
4. It shows what it will add to Claude Code and waits for your OK, then checks each tool.

You can close it any time and run the same command to carry on. To open the console later, run this from the repo folder:

```
uv run --project tools/console --frozen --no-sync console open
```

## Tools

Each tool has its own README with the details.

### Core

| Tool | What it does |
|---|---|
| [console](tools/console/README.md) | Local web page to chat with your main agent and watch the others |
| [sessions](tools/sessions/README.md) | Runs the main agent and background agents in your git repos |
| [brief](tools/brief/README.md) | Catches you up on what happened while you were away |
| [usage](tools/usage/README.md) | Tracks your 5-hour and weekly Claude limits |
| [contextmeter](tools/contextmeter/README.md) | Tells agents how full their context is |
| [agentguard](tools/agentguard/README.md) | Stops subagents from starting on a pricier model by accident |
| [backup](tools/backup/README.md) | Nightly encrypted backup to another drive or Proton Drive |

### Everyday

| Tool | What it does |
|---|---|
| [mail](tools/mail/README.md) | Searches, reads and drafts Gmail |
| [calendar](tools/calendar/README.md) | Reads Google Calendar and adds events. Needs mail |
| [mail-digest](tools/mail-digest/README.md) | Emails you a short digest each morning: what's due, what your new mail means and one top news story. Needs mail, and can read urgent items aloud if you set up audiohub |
| [browser](tools/browser/README.md) | Lets agents use their own browser profile on sites you allow. Needs vault |
| [vault](tools/vault/README.md) | Fills logins without showing the AI your password |
| [scheduler](tools/scheduler/README.md) | Runs things at a set time or when something happens. Needs sessions |
| [rcs](tools/rcs/README.md) | Searchable archive of your Android phone's texts. You build its engine with Go |
| [fleet](tools/fleet/README.md) | Shows which of your devices are online and moves Signal to a new PC, over Tailscale |

### Voice and hardware

| Tool | What it does |
|---|---|
| [audiohub](tools/audiohub/README.md) | Voice chat, spoken notifications and music control. Spotify search needs Premium |
| [sleepmode](tools/sleepmode/README.md) | Darkens your screens while the PC keeps working. Can turn off RGB lights through OpenRGB |
| [whiteboard](tools/whiteboard/README.md) | Lets agents see and draw on a real whiteboard. Needs a projector and webcam |
| [phone-app](tools/phone-app/README.md) | Android app for the console and voice. You build it yourself, it isn't in the setup list |

### Extras

| Tool | What it does |
|---|---|
| [rooms](tools/rooms/README.md) | Chat, shared files and a shared agent with other people's Signal installs |
| [analysis-chamber](tools/analysis-chamber/README.md) | Researches a question and writes a report, with a critic checking it. Large download |
| [jobhunt](tools/jobhunt/README.md) | Applies to jobs on a schedule from your profile and resume. Needs browser |
| [trading-desk](tools/trading-desk/README.md) | Trades a fixed pot on Alpaca. Starts on paper accounts |
| [keyforge](tools/keyforge/README.md) | Turns text into human-like keystroke timings. Downloads its trained model (about 740 MB) during setup, or you can use your own |

There are also skills you call from Claude Code, like [council](.claude/skills/council/SKILL.md) to debate a decision, [scope](.claude/skills/scope/SKILL.md) to plan a project and [copytone](.claude/skills/copytone/SKILL.md) to write in your own style.

## Off by default

A tool you don't pick isn't installed or added to Claude Code. These stay off until you turn them on, even with their tool set up:

- Full auto, which lets every agent the console runs use any tool without asking
- Phone access to the console, which goes over Tailscale
- Texting other people through rcs
- Local models and Codex

The browser also starts with no sites allowed.

## Staying in control

- **Approvals.** By default, sending mail and browser purchases, sends and deletes wait for you to click Allow. So do risky actions by the console's agents, and no answer counts as no. Common commands that only read, like `ls`, run without asking, and you can list more with `sessions read-only add`. You can loosen the rest in settings.
- **Exceptions.** jobhunt and analysis-chamber run Claude with its permission checks off, and jobhunt submits applications without asking you each time. Read their READMEs before you turn them on.
- **What stays on your PC.** Sign-ins, your email address, logs and your notes are kept in local files that git ignores, and speech recognition and Claude's voice run locally.
- **What leaves it.** Anything an agent reads to do a job, such as an email or a web page, goes to the company that runs its model, so Anthropic for Claude and OpenAI for Codex. A local model runs on your PC, but its agent can still send text out through a tool or a shell command, and a job that fails on it can move to Claude or Codex if they're on. Private mode never moves a job. Tools also talk to the services they're for, such as Google, Spotify or the digest's news feed (BBC by default).

## Local models, Codex and private mode

These are new, only lightly tested, and only work on Linux for now. Turn the first two on in the console under Settings > Models.

- **Local models** need [OpenCode](https://opencode.ai) 2 and a model server on the same PC, such as LM Studio, Ollama or llama.cpp. The model needs at least 24,000 tokens of context, or 48,000 to run the main agent.
- **Codex** needs its own CLI and sign-in.
- **Private mode** is a switch when you start a new manager in the console. One agent does the job on a local model, with no fallback to a cloud one. Shell, web and mail are off unless you tick them, and ticking them can let text leave your PC.

## Known limits

- Approvals help catch mistakes, but they aren't a sandbox. An agent with a shell runs as your user.
- Windows Hello in the vault hasn't been tested end to end. Try it with an unimportant login first.
- trading-desk hasn't run unattended for a full market day yet, so stay on paper accounts.
- rcs uses an unofficial Google Messages client that Google could break, and in rare cases it could get your account suspended.
- Voice is set up for English, and the browser's purchase, send and delete checks look for English words. You can change both in their settings.

Some docs mention things like "spec 7.2". Those are unpublished design notes you can skip.

## Updating

Use the Updates card in the console under Settings > Advanced, or run these from the repo folder:

```
uv run --project tools/console --frozen --no-sync console update check
uv run --project tools/console --frozen --no-sync console update apply
```

If you changed any files, `apply` stops if your edits clash with the update. Otherwise it saves them in a commit first. Restart the console afterwards. `console update undo` takes the last update back.

If you set up mail before December 23, 2026, the update will say that `self_send.py` and `paths.py` clash. Your email address used to be saved in those two files. Run `update check`, then this, then `update apply`:

```
git checkout upstream/main -- tools/mail/src/mail_tool/service/self_send.py tools/calendar/src/calendar_tool/paths.py
```

Then save your address again with `.\setup.cmd step mail email` (Linux: `./setup.sh step mail email`).

If you set up the job hunt before December 27, 2026, your runbook is still the old copy, and it keeps working. The new job emails and preferred jobs stay off until you turn them on: [job-notices](tools/job-notices/README.md#turning-it-on-after-an-update) has the steps.

If you use voice from your phone, add `owner_login` under `[phone]` in `tools/audiohub/audiohub.toml` after updating. The page refuses your phone through Tailscale until you do. [PHONE.md](tools/audiohub/PHONE.md) says where to find your login.

If you built the Android app, delete the old `tools/glasses` folder after updating. It's now `tools/phone-app`, so move your signing key there first if you kept it in the old folder.

## Read more

- [GUIDE.md](GUIDE.md) shows how it fits together and what to say to each tool.
- [SETUP.md](SETUP.md) covers settings, removing a tool and what setup writes.
- [AGENTS.md](AGENTS.md) has the rules the agents follow.
- [life/README.md](life/README.md) explains the optional folder for your notes.

## License

Free for personal and other noncommercial use under the [PolyForm Noncommercial License 1.0.0](LICENSE). Commercial use needs a separate license, see [COMMERCIAL.md](COMMERCIAL.md). Dependencies carry their own licenses.
