# server/tool_pages

What each tool's page reads on the server (plan m2, u06). The page has five parts: **status**, **settings** and **activity** are the same for every tool (read by `frame/`), **view** and **advanced** are the tool's own (a `Provider`).

- `discovery.py`: `providers()` (cached) finds every `PROVIDER` in the modules of each group subpackage (`agents/`, ...; not `frame/`, not `_`-modules). `discover_providers(package)` is the uncached core. `ProviderRegistryError` at start for a module with no `PROVIDER` or two for one tool. `serve` calls it first, so a broken provider stops the start.
- `read_cache.py`: `MinuteCache`, one read a minute (a failed read held the same way, concurrent callers share it). Mail, calendar and Texts use it for their reads, and the browser, KeyForge, trading desk and vault providers for their `check` runs, so the 10 s page poll and the 30 s tab badge share one process a minute. Each provider instance keeps its own.
- `frame/`: the contract and shared reads, see `frame/README.md`.
- `agents/`: the sessions, usage and analysis chamber providers, see `agents/README.md`.
- `comms/`: the mail, calendar, Texts (rcs), mail digest and brief providers, see `comms/README.md`.
- `desk/`: the trading desk, KeyForge, job hunt, browser and vault providers (one subpackage per tool, `_shared/` for what they share), see `desk/README.md`.
- `schedule/`: the Scheduler provider, see `schedule/README.md`.
- `hardware/`: the Audio hub, Whiteboard, Sleep mode and Fleet providers and the hardware activity observer, see `hardware/README.md`.

**Adding a tool's page data:** a module in a group (or a new group package) with `PROVIDER = <class with tool, view, advanced>`. No shared table changes.

The routes are `server/routes/tool_pages/`. Depends on `agents` (daemon client), `setup_cli`, `tool_switches` and `paths`; no tool package is imported (tools stay standalone).
