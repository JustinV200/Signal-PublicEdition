# remote

Runs one or more of the room-proof harness's installs on another PC (Linux, reached over ssh), so
the scenarios in `../room_proof/` prove two real machines.

## Set up the other PC

A checkout of this repo at the same commit (default `~/signal-vmproof`), `uv` in `~/.local/bin`,
the sidecar in `tools/rooms/bin/`, and `uv sync --frozen` done for `tools/rooms` and
`tools/sessions`. Python installed by uv goes in the checkout's `.tools/uv-python`.

## Run

```
$env:SIGNAL_PROOF_SSH = "-i <key file> -o BatchMode=yes -o ServerAliveInterval=15"
uv run --project tools/rooms --frozen python tools/rooms/scripts/room_proof/runner.py --remote b=user@host join
```

`--remote` is repeatable. `SIGNAL_PROOF_REMOTE_DIR` names another checkout folder. Addresses and
key paths stay on the command line or in the environment, never in the repo.

## How it works

`pipe.py` keeps one `ssh ... python -u agent.py` per PC and sends it one JSON line per op
(`codec.py`). `install.py` is an `Install` whose daemon the agent runs; `path.py` and `calls.py`
let the scenarios reach its folders, keys and clones. `ops/` is what the agent can do: files only
under its own temp folder (in `/var/tmp`, on disk: a tmpfs `/tmp` can be smaller than
Rooms' free-space reserve), and only installs and clones it made. When the pipe closes the agent
stops what it started and deletes that folder (`--keep` leaves it).

## Limits

- `--real-agent` can't use a remote install: it needs a logged-in Claude CLI there.
- `scenario_agent.py`: C must stay local (its stand-in console is a live local process).
- A remote sidecar link only dials rendezvous, so `scenario_pairing.py`'s A must stay local.
- `scenario_mcp.py`'s A must stay local (the MCP server runs in the runner).
- `scenario_wip.py`'s A must stay local (it sends from A's sidecar and plants a bundle in A's
  state folder with local file code).
- Depends on `../proof_install.py`, `../msg_echo.py` and the fakes in `tools/rooms/tests/fakes/`.
