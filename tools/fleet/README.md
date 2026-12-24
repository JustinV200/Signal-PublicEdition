# fleet

Moves Signal from one PC to another, once, over your tailnet. The old PC is turned off and keeps
all its data; the new PC ends up running what the old one ran.

Run every command in your own terminal, in the Signal folder, as
`uv run --project tools/fleet fleet <command>`.

## Commands

| Command | What it does |
|---|---|
| `migrate --new` | On the new PC, first. Shows a code and waits. |
| `migrate --old` | On the old PC. Asks for the code, shows what goes, and asks before handing over. |
| `migrate --check` | Read only, no other PC: what a move would stop, send and leave behind. |
| `cancel` | Undo a move that hasn't handed over. |
| `take-back` | Old PC: be Signal again when the new PC is gone for good. |
| `finish-alone` | New PC: take over when the old PC is gone for good. |
| `status` | Where the move stands and the one command to run next. |
| `checklist` | What is left to do by hand on the new PC. |
| `check` | One JSON line for setup: whether Tailscale is ready here. |
| `devices [--json]` | Your devices on Tailscale (this PC, other PCs, phones) with online or offline and last seen. Read only; works from any checkout and during a move. `--json` prints one object on the last line, for the console's Fleet page; it never prints your login, addresses, keys or DNS names. |

If a move stops (a dropped link, a closed window, a full disk), fix what the words name and run
the same commands again. Nothing is lost by rerunning.

The console's Fleet page shows the `devices` list and the phones paired with the console. Turn on its
Show tab in the console under Settings > Tools.

## If the new PC died while placing Signal's own files

A kill during the `git reset --hard` of Signal's own folder can leave fleet's source half
written. On the new PC, in the Signal folder:

1. Run `uv run --project tools/fleet fleet migrate --new`, which finishes the move. Go on only if
   fleet itself doesn't start.
2. Delete `.git/index.lock` if it is there (`Remove-Item .git/index.lock`, or
   `rm .git/index.lock`).
3. `git restore --source=HEAD --staged --worktree -- tools/fleet packages`
4. Run step 1 again.

## Where things are

State is in `tools/fleet/.state/` (ignored by git): the move's records, `fleet.log`,
`replaced/` (files of the new PC that the move replaced) and `from-old-pc/` (files of the old PC
that weren't put in place).

## Code

`src/signal_fleet/`: `cli/` (the commands), `move/` (the order of a move), `link/` (pairing and
the connection), `payload/` (what goes), `gitwork/` (git work), `place/` (putting it in place),
`machine/` (turning Signal off and on), `tools/` (the other tools), `checklist/`.

## Tests

`uv run --project tools/fleet --frozen pytest -q -c tools/fleet/pyproject.toml --rootdir tools/fleet tools/fleet/tests`

They use fakes and made-up folders. The rehearsal over two VMs is in `tests/rehearsal/`.
