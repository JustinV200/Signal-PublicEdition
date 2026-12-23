# machine/

This PC's side of a move: turning Signal off, proving it, turning it on again, and the handover's
rename.

## Public API

- `Machine(paths, job_limit_s=...)`: `refuse_own_terminal`, `what_is_on`, `turn_off` (waits for a
  job run, keeps the daemon locks), `turn_on(was_on, held, also, old_name)`, `release_locks`.
  `machine.switches.not_setups(known)` lists the tasks or units setup doesn't know.
- `hand_over(paths)`, `take_back(paths)`, `has_identity(paths)`, `identity_is_moved(paths)`
- `let_go_of_jobs`, `jobs_let_go`, `clear_job_claim`, `wait_for_job_run`, `OLD_PC_LIMIT_S`
- `Switches`, `default_switches(paths)`, `Proof`

`turn_off` also stops the daemons no task holds (`on_demand.py`: sleep mode's keeper, the
whiteboard daemon, the voice hub), and the proof requires them down.

`also.py` holds the rule for the tools the old PC had on (`turn_on`'s `also`).

No process tree is ever killed. On Windows `windows_processes.py` proves each process of a task
and it's ended by its exact PID; the job run's task and service are never stopped.

## Depends on

`move` (`WasOn`), `paths`, `proc`, `errors`, `signal-jsonstate` (the lock). It runs `setup`,
`sessions`, `jobhunt`, PowerShell and `systemctl`.

## Tests

`tests/machine/conftest.py` fails any test that starts a real program or touches a live daemon.
