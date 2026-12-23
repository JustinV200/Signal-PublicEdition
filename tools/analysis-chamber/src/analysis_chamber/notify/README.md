# analysis_chamber.notify

Progress and done notices for a run (spec 7.8). Contract: [../../../DESIGN.md](../../../DESIGN.md).

## Public API

`Notifier(config, append_brief=..., hub=...)`, all methods `async`:

- `progress(manifest)`, `closed(manifest)`: no-ops. A run's progress and end show on the chamber's tool page (m2 D6); the daemon still calls them.
- `done(manifest, top_finding, report_path)`: brief entry and voice ping. The finding appears in the brief and voice only when `manifest.personal is False`; personal (or unanswered) runs say "see the run folder".

A failing channel is logged with the run id and never stops the others or raises.

## Depends on

`config`, `runs`, `signal_brief`, `signal_hub_notify`. The hub address is a constant (127.0.0.1:8765); the token path (audiohub's `.cache/ipc-token`) comes from `config.repo_root`.
