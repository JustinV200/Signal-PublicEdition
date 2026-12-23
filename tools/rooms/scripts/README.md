# rooms scripts

- `two_installs.py`: the two-install proof (two throwaway installs meet over real iroh links;
  see the rooms README). Needs the sidecar binary and internet for n0's relays.
- `msg_echo.py`: the M4 message proof (A sends B frames, B's Python echoes them, admission is
  enforced; `--mode direct|relay|both`). Same needs as `two_installs.py`.
- `pair_echo.py`: the M4 pairing-transport proof (B dials A's rendezvous endpoint by a node id it
  derived itself; `--mode direct|relay|both`). Same needs as `msg_echo.py`.
- `proof_install.py`: one throwaway install (create, start, stop its daemon), shared by the
  script and `tests/integration/`. Depends on `signal_rooms` only.
- `room_proof/`: the multi-install live proof harness (`runner.py <scenario>`, N installs per
  scenario, PASS/FAIL table; see its README). `processes.py` holds its process helpers.
- `remote/`: runs some of that harness's installs on another PC over ssh (see its README).
