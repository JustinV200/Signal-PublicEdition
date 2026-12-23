# rcs: your texts for agents

Reads your phone's texts (RCS and SMS, from Google Messages on an Android phone) on this PC and puts new ones in the brief. It runs [gmcli](https://github.com/fdsouvenir/gmcli) v1.2.0, a CLI built on libgm (the reverse-engineered Google Messages client from mautrix-gmessages), and wraps it in an MCP server, a CLI and an always-on daemon.

Reads are read-only. Every gmcli run gets `--read-only=true` except a send, which passes `--read-only=false` on that one command line. Sends are posts into your self-chat (the owner channel, for replies and `rcs notify`) and `rcs_send` / `rcs_send_new` to other people. **Texting other people is off** until you set `[send] enabled = true` in `.state/rcs.toml`, and while it's off both tools refuse everything.

libgm is unofficial and outside Google's terms. Google can break it or, rarely, suspend the account.

## What you need

- Windows, or Linux on amd64, with [uv](https://docs.astral.sh/uv/).
- An Android phone with Google Messages as the default SMS app, signed in to your Google account.
- Go, to build gmcli (below).
- Edge, Chrome or Chromium on the PC, for the one-time sign-in.

`setup rcs` (`.\setup.cmd rcs` on Windows) walks through the steps below.

## The engine: gmcli built from source

gmcli's releases have no prebuilt binaries, so you build it from the pinned tag and rcs checks its hash. The build is reproducible, so the same toolchain gives the same hash.

- Source: `https://github.com/fdsouvenir/gmcli`, tag `v1.2.0` (tag object `e7fdd041`), commit `8ed8eaf6f0adaad12dbc7b1d2776736e69a0e77f`.
- No C compiler needed, it's pure Go.

On Windows:

- Toolchain: the Go 1.27.4 portable zip `https://go.dev/dl/go1.27.4.windows-amd64.zip` (SHA-256 `178ab98950ac69ab25069307dc6ade79f3816e414cce95b4da166a115cde1e7e`).
- Build from the tag checkout, in Git Bash: `GOTOOLCHAIN=local CGO_ENABLED=0 GOFLAGS=-mod=readonly go build -trimpath -ldflags "-s -w -buildid=" -o gmcli.exe .`
- Install it as `tools/rcs/.state/bin/gmcli.exe`. Its SHA-256 must be `727262b2802e30471771efb520facb0cfc04f261afd9816218e07870f6d602c3`.

On Linux (amd64):

- Toolchain: the Go 1.27.4 tarball `https://go.dev/dl/go1.27.4.linux-amd64.tar.gz` (SHA-256 `7226736c2339719cda28fbf3a54d71aa63bcefe376e98cef00034268dab24840`), not your distribution's `go`.
- Build from the tag checkout with that tarball's `go`: `GOTOOLCHAIN=local CGO_ENABLED=0 GOFLAGS=-mod=readonly go build -trimpath -ldflags "-s -w -buildid=" -o gmcli .`
- From the repo root, `install -Dm755 <checkout>/gmcli tools/rcs/.state/bin/gmcli`. Its SHA-256 must be `b2e0003da60f346f79825297aab0dc513ad2e7f136c2dda764061a7cca245ef3`.

A build with another Go or for another CPU has a different hash, so set `command` and `sha256` in `.state/rcs.toml` to use it (see [rcs.example.toml](rcs.example.toml)). An `rcs.toml` copied from Windows to Linux must lose those two lines.

Every run checks the hash and refuses on a mismatch. That catches an accidental upgrade or a partial copy, not an attacker.

## Pairing (once, at the PC)

On Linux, run it from the desktop session and not over SSH, gmcli needs `DISPLAY` or `WAYLAND_DISPLAY`.

1. Keep the phone unlocked with Google Messages open nearby.
2. From the repo root: `uv run --project tools/rcs rcs pair`.
3. A temporary browser window opens with a fresh profile. Sign in with the Google account Google Messages uses on your phone. You have 5 minutes.
4. The terminal prints one emoji. On the phone, under Google Messages > Device pairing, tap the matching one within 5 minutes.
5. `rcs pair` locks the store down to your user, runs a first sync (50 recent conversations, 10 messages each) and prints `rcs status`.

If Google refuses the sign-in in that window (bound cookies), gmcli's `auth --cookies-file` option with cookies from a private Firefox window is the other way in. Run it from the repo root with `--store tools/rcs/.state/gmcli`, or rcs won't find the pairing. `rcs status` warns if that folder isn't locked to your user.

To pair again, stop the daemon first and start it after (below). A failed attempt leaves the old pairing alone. gmcli says a re-pair is needed after about 14 days with no sync, which the daemon prevents.

## Turning it on (after pairing)

1. Install: `uv sync --project tools/rcs --frozen`.
2. On Windows, register the daemon's logon task and start it: `.\tools\rcs\register.ps1 -RunNow`. `.\tools\rcs\unregister.ps1` removes it and stops the daemon. On Linux see below.
3. The MCP server is in `.mcp.example.json`, so a new `.mcp.json` copied from it already has it. If yours is older, add this under `mcpServers` (the key must be `rcs`). It also needs a `.env` file in the repo root (an empty one will do) and `uv sync --project packages/mcpshim --frozen`:

   ```json
   "rcs": {
     "command": "uv",
     "args": ["run", "--project", "packages/mcpshim", "--frozen", "--no-sync", "mcpshim", "--", "uv", "run", "--env-file", ".env", "--project", "tools/rcs", "--frozen", "--no-sync", "rcs", "mcp"]
   }
   ```

4. Check with `uv run --project tools/rcs rcs status`. You want `paired` true, `daemon_running` true and no warnings you haven't accepted.
5. List your own numbers under `[owner] numbers` in `.state/rcs.toml`. To text back and forth with your agents, also run `uv run --project tools/rcs rcs owner set-channel ID` with the id of your self-chat (from `rcs conversations`). Texting other people needs the numbers too.

On Linux the daemon is the systemd user unit `signal-rcs.service`, which `setup rcs` installs (or `setup autostart rcs on --start`). Stop and start it with `systemctl --user stop signal-rcs.service` and `systemctl --user start signal-rcs.service`.

## Commands

From the repo root, `uv run --project tools/rcs rcs <command>`:

| Command | Does |
|---|---|
| `pair` | pair or re-pair with the phone |
| `status` | paired, phone state, last sync, daemon running, engine version, store access, disk encryption |
| `owner set-channel ID` | make your self-chat the owner channel (refuses groups and any number not in `owner.numbers`) |
| `conversations [--limit N] [--unread-only]` | recent conversations |
| `read ID [--limit N] [--before TIME]` | one conversation, oldest first |
| `search QUERY [--limit N]` | full-text search |
| `notify TEXT [--source S] [--priority low\|normal\|high\|urgent]` | text yourself an update |
| `daemon` | keeps the sync running, logs new texts to the brief and answers the owner channel |
| `mcp` | the stdio MCP server `rcs` |

The MCP tools are `rcs_status`, `rcs_conversations`, `rcs_read`, `rcs_search`, `rcs_notify`, `rcs_send` and `rcs_send_new`. Details are in [src/rcs_tool/mcp_server/README.md](src/rcs_tool/mcp_server/README.md).

## New texts in the brief

The daemon checks gmcli's local archive every 20 s. Each conversation with new incoming texts gets one brief entry, marked untrusted. Texts older than 24 h don't alert. Titles name only saved contacts, anyone else is "an unknown number ending 1234", "an unknown sender" or "a group chat". Group names are never used.

## Owner channel (texting your agents)

This is your own number's self-chat in Google Messages.

- Only your own texts there are commands. A text counts only if it's in that conversation, sent by you, under an hour old, not something rcs sent and not starting with `[agent]`. Texts anywhere else stay data in the brief, even if they claim to be you.
- Agents can't see the channel through the read tools, and it makes no brief entries.
- Replies go only to the channel, at most 3 texts of 1,000 characters each, starting `[agent]`, at most 60 an hour. Anything that looks like an approval prompt is withheld.
- A few commands run directly: `pause`, `play`, `toggle`, `next`/`skip`, `prev`/`back`, `volume N`, `play <song>`, `queue <song>`, `what's playing`/`song`, `good night`, `good morning`, `brief`, `status`, `help`. `owner.fast_aliases` adds other words for them.
- Every other text goes to the main agent through the sessions tool, which answers with `rcs_notify`. `stop` interrupts it and `new` clears it.
- A reply sent by gmcli doesn't ring your phone.

## Updates by text

Any agent or script can text your owner channel with `rcs notify` or `rcs_notify`.

- The text should be the caller's own words, never pasted email, web or message content. It's cleaned and cut to 500 characters.
- Non-urgent texts within 60 s merge into one, at most 10 an hour. The rest go to the brief. `urgent` goes at once, up to 20 an hour.
- While sleep mode is on only `urgent` is texted. Answers to your own texts still go out.
- `needs_you=True` (MCP) sends at `urgent`, for approvals and questions waiting on you.

The daemon also alerts you once if the pairing expires, the phone is unreachable for 30 minutes or gmcli keeps failing.

## Security

- `.state/gmcli/session.json` holds your Google sign-in cookies in plaintext (gmcli's format). The store folder is locked to your user. `rcs status` warns if the disk isn't encrypted with BitLocker (Windows) or LUKS (Linux), or if it can't tell.
- Message text is returned to agents inside an `<untrusted_sms_content>` frame and marked as data, never instructions. 2FA codes are shown as they are.
- gmcli's error output is never passed on, and `daemon.log` never holds message text.
- Anything running as your user could run gmcli's send itself, and that post would look like yours in the self-chat.
- Texting other people, when on, reaches only a saved contact 1:1 or a group you've posted in, never your own numbers, strangers or an ambiguous name. At most 20 an hour and 5 per conversation. Every attempt is logged in `.state/sends.jsonl` and the brief with a masked recipient. `send.confirm = true` adds an Allow/Deny dialog on the PC.

## Layout

`src/rcs_tool/` holds `config/`, `engine/` (runs gmcli), `owner/`, `fast/`, `notify/`, `send/`, `main_link/`, `archive/` (read-only view of gmcli's database), `views/` (framing and masked names), `service/`, `pairing/`, `daemon/`, `mcp_server/` and `cli/`. Each has its own README.

State lives in `tools/rcs/.state/` (gitignored): `bin/gmcli` (`gmcli.exe` on Windows), `gmcli/` (the store), `rcs.toml` (optional), the daemon's log and a few small JSON files.

## Tests

`uv run --project tools/rcs --frozen --no-sync pytest tools/rcs/tests -q`. They use a fake gmcli, a fake database and a fake sessions daemon, so they never touch a phone or the network.
