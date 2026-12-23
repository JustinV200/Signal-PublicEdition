# sleepmode.hyprland

The Linux side of the screens and the keeper's input, on Hyprland (Lua config).

## Public API

- `HyprScreens(settle_s=1.0, sleep=time.sleep)` meets `control.deps.Screens`. `power_off` turns outputs off with dpms and counts one as off only if Hyprland then says so (else `BLACK_WINDOW`). `power_on` enables every output and stops the input guard, telling its keeper first: one still up 10 s later belongs to a sleep that overlapped the wake, and wakes everything.
- `HyprInputWatch(grace_s, mouse)` has `InputWatch`'s methods. It installs `input_guard.lua` inside Hyprland and reads its events from `.socket2.sock`; a config reload reinstalls the guard. The guard carries an owner id, so a replaced keeper's `close()` leaves a newer keeper's guard alone. Raises `OSError` when Hyprland can't be reached.
- `HyprCover(rects)` has `BlackoutWindows`' shape: one tkinter process (`cover_window.py`) per output, placed by a window rule. Failures are logged, never raised.
- `require_lua_hyprland()` raises unless Hyprland takes Lua; sleep runs it before changing anything.
- `HyprlandError` (an `OSError`): a `hyprctl` call failed (`ctl.py`).

The guard turns the screens on by itself, so a hung keeper can't leave them dark. Media, volume, browser and launch keys never wake, and no key code leaves Hyprland.

## Depends on

`sleepmode.config`, `sleepmode.screens` (results), `signal_displays`, `hyprctl`, tk.
