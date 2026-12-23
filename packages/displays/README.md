# signal_displays (packages/displays)

Lists the attached monitors and picks the projector by name, on Windows and on Linux with Hyprland. Used by `tools/sleepmode` and `tools/whiteboard`.

## Public API (`from signal_displays import ...`)

- `list_monitors() -> list[Monitor]`: ctypes `EnumDisplayMonitors` on Windows (per-monitor-DPI-aware), `hyprctl monitors -j` elsewhere.
  - `Monitor` has `device_name` (`\\.\DISPLAY1`; on Linux exactly Hyprland's output name, such as `DP-1`), `friendly_name` (EDID, e.g. `PROJ-1 TV`; `""` if unavailable), `x, y, width, height`, `is_primary`, `scale` and `handle` (the Windows HMONITOR, valid until the display layout changes; 0 on Linux).
  - On Linux `x, y` are Hyprland layout coordinates, `width, height` follow the rotation, and the primary is the monitor at (0,0), else the first.
  - `logical_size` is the CSS-pixel size of a fullscreen page on that monitor.
  - Raises `OSError` if enumeration fails, including when no Hyprland session runs. Windows friendly names are best-effort: a failure logs a warning and leaves them empty.
- `pick_projector(monitors, name_match)` / `find_projector(name_match)`: a case-insensitive substring of the friendly or device name, else the first non-primary display. Raises `ProjectorNotFoundError`.
- `friendly_names() -> dict[str, str]`: device name to EDID friendly name.
- `hyprctl(*args) -> str`: run `hyprctl --instance 0 ...` (Linux); raises `OSError` in words.

## Depends on

The standard library only. Windows 10+ (`SetThreadDpiAwarenessContext`, `GetDpiForMonitor`), or Hyprland (`hyprctl`) on Linux. Tools add it with `uv add --editable ../../packages/displays`.

## Tests

```
uv run pytest
```
