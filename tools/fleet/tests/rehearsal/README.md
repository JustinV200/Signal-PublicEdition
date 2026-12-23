# rehearsal

A real move between two Linux VMs with made-up data, over SSH tunnels in place of Tailscale.
Never on a PC with a live Signal: `old.py`, `new.py` and `make_fixture.py` refuse without their
marker or their throwaway user.

## Build

1. On each VM, a throwaway user whose name starts with `fleet` (`sudo useradd -m`, your SSH key,
   `sudo loginctl enable-linger`, `uv` in its `~/.local/bin`).
2. Old: a tar of the repo's files and the rooms sidecar, then
   `python3 make_fixture.py old <repo.tar> <sidecar>`. It writes `~/signal.bundle`.
3. New: copy that bundle over, then `python3 make_fixture.py new <signal.bundle> <sidecar>`.
4. From the host, two tunnels so that port 18480 on the old VM reaches 18480 on the new one:
   `ssh -N -L 28480:127.0.0.1:18480 <user>@<new>` and
   `ssh -N -R 18480:127.0.0.1:28480 <user>@<old>`.

## Run

`uv run --project tools/fleet --frozen python tools/fleet/tests/rehearsal/new.py migrate --new`
on the new VM, `old.py migrate --old` on the old one. Set `SESSIONS_DAEMON_PORT` to the marker's
`sessions` port in any shell that runs Signal commands.

`verify.py list before.json` before the move and `list after.json` after it, then
`verify.py compare before.json after.json`. Expected differences: line endings of files the old
checkout held with CRLF, file modes (0644 or 0600), `.env`, a config the new PC already had,
daemons' own state and logs, and staged changes arriving unstaged.

To move back, swap `role` in both `~/fleet-rehearsal` markers, turn the tunnels round, and run
`old.py` and `new.py` on the other VMs.

## Remove

`sudo loginctl disable-linger <user>; sudo loginctl terminate-user <user>; sudo userdel -r <user>`
on both VMs, and stop the two tunnels.
