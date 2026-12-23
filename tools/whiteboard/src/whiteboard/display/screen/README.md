# whiteboard.display.screen

Find the projector, and put the board page fullscreen on it. Monitor listing and picking come from `packages/displays` (`signal_displays`) and are re-exported here.

## Public API (`from whiteboard.display.screen import ...`)

- `Monitor`, `list_monitors()`, `pick_projector(monitors, name_match)`, `find_projector(name_match)`, `ProjectorNotFoundError`: see `packages/displays/README.md`.
- `launch_kiosk(url, monitor, profile_dir, edge_path="") -> KioskWindow` closes any kiosk already using `profile_dir`, then starts the browser. `KioskWindow.close()` closes it again: a polite close (WM_CLOSE, SIGTERM on Linux), then a forced kill after 5 s.
- `kiosk_command(...)`, `find_edge(...)`, `close_kiosk(profile_dir)`, `find_kiosk_browser_pids(profile_dir)`.

## Edge flags (Windows)

`msedge.exe --kiosk <url> --edge-kiosk-type=fullscreen --window-position=<x/scale>,<y/scale> --window-size=<logical w>,<logical h> --user-data-dir=.state/edge-profile --no-first-run --no-default-browser-check --hide-crash-restore-bubble --disable-features=Translate`

- `--window-position` takes logical (DIP) coordinates: with both displays at 150%, the projector at physical X=1920 is `1280,0`. With those flags, the window lands on the projector's exact physical bounds, fullscreen, with no frame.
- Kiosk mode runs InPrivate, so nothing persists between runs.
- The started `msedge.exe` relaunches itself and exits. The kiosk is therefore found by the `--user-data-dir` in its command line (via PowerShell `Get-CimInstance`), not by the Popen handle.
- A graceful `taskkill /PID <browser>` without `/T` closes it cleanly. With `/T`, taskkill tries the children first, and they refuse.

## Dependencies

`packages/displays`. Windows 10+ with Edge, or Linux with Hyprland and a Chromium-family browser.

## Linux (`linux_kiosk.py`, `linux_processes.py`)

- Hyprland starts the browser: `hyprctl --instance 0 dispatch 'hl.dsp.exec_cmd("<command>", { workspace = "2 silent" })'`, where the workspace is the projector output's active one (`name:<name>` when it has no id). That gives a fullscreen window there without taking focus. It needs Hyprland's Lua config; any reply but `ok` is an error.
- Flags: `--kiosk --user-data-dir=.state/edge-profile --ozone-platform=wayland --no-first-run --no-default-browser-check --hide-crash-restore-bubble --disable-features=Translate --password-store=basic <url>`. The URL is last because it carries the token.
- The kiosk is found in `/proc/<pid>/cmdline` by its `--user-data-dir`, which must be a whole argument (or part of Chromium's own space-joined rewrite), so a command that only mentions the profile is left alone.
