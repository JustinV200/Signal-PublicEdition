# sleepmode

Sleep mode for the screens. It turns every monitor off (or black), puts a dim night sky on the whiteboard projector if there is one, turns the RGB lights off, and keeps the PC awake so agents keep running. The screens and lights come back at a set time, when you ask ("good morning"), or when you use the keyboard or mouse.

It never puts the PC to sleep, hibernates it or logs off, and it doesn't change the power plan. No admin rights needed. Windows 11, or Arch Linux with Hyprland; Python 3.12, uv. The sections below describe Windows; what differs on Linux is under [Linux](#linux-arch--hyprland).

## Setup

1. `setup sync sleepmode` (from the repo root).
2. The MCP server is registered in the repo's `.mcp.json` as `sleepmode`. Reconnect MCP (`/mcp`) in open sessions to get the tools.
3. Voice: the voice brain runs every tool of the servers in audiohub's `[brain] auto_allow_mcp_servers` without asking, and that list already includes `"sleepmode"`. If your `tools/audiohub/audiohub.toml` sets its own list, keep `"sleepmode"` in it.
4. RGB lights (optional): install OpenRGB (portable, at `%LOCALAPPDATA%\Programs\OpenRGB\OpenRGB.exe`) and save the daytime look as an OpenRGB profile named `day`. Without OpenRGB, the lights are left alone.
5. Per-machine options go in `sleepmode.toml` (gitignored; copy `sleepmode.example.toml`): `[lighting] enabled`, `openrgb_path`, and vendor `off_commands`/`restore_commands`; `[input] mouse_move_px` and `mouse_move_window_s` (how far the mouse must move to wake it), or `mouse_wakes = false` so only a key does.

## Commands

```
uv run --project tools/sleepmode sleepmode sleep [--wake 07:00]
uv run --project tools/sleepmode sleepmode wake
uv run --project tools/sleepmode sleepmode status [--json]
```

- `--wake` takes `07:00`, `7`, `7am`, `6:30 pm`, or an ISO date-time like `2026-10-20T07:00`. A clock time means the next time it comes round.
- Running `sleep` while asleep updates the sleep: the same keeper, session and projector carry on. Without `--wake`, the wake time already set is kept, even one that has just passed (the keeper then wakes at once). Typing `sleep` is keyboard input, which wakes sleep mode first, so that only holds through MCP or voice.
- `wake` is safe to run any time, as often as you like.
- `status --json` prints `{"asleep", "since", "wake_at", "woke_at", "woke_by", "keeper_running", "monitors", "lighting", "notes"}` (times ISO 8601 or null; the last three are lists, empty when sleep mode never ran; a monitor is `{"device_name", "friendly_name", "method", "detail", "is_projector"}`) for other tools; the scheduler reads it for its sleep conditions and pauses. `asleep` is what the state file says; asleep with `keeper_running` false is a sleep that was interrupted (or is still starting), and plain `status` says so.

## Tool schedules contract

`sleepmode schedules [--json]` prints `{"version": 2, "schedules": [row]}` (spec 7.18) for the Scheduler page. There is one row, id `wake`, only while asleep with a wake time (the wake task exists exactly then); otherwise `schedules` is `[]`. The row has `id`, `name`, `next_run` (the wake time, ISO 8601 with the local UTC offset), `last_run` (the last wake), `last_result` (`ok` only when the wake task did it; a wake by input or request leaves it null and `last_detail` says who), `paused`, the flags `can_pause` (false), `can_run_now`, `can_remove` and `can_edit` (true), `words` ("Once, to end sleep mode"), `when` (`{"kind": "datetime", "value": "YYYY-MM-DDTHH:MM", "tz": null}`, naive local), `options` (`[]`) and `why_not` (the words for a disabled button; `pause` is "a one-time wake can't be paused; move it or remove it") and `changed_outside` (null, or words when the wake task's own start time in Task Scheduler differs from `wake_at` by a minute or more, or the task is missing; read with `schtasks /Query /XML`, and null when it can't be read).

Commands (each exits 1 with `sleepmode: <words>` on stderr when refused):
- `sleepmode schedules run wake` is `sleepmode wake`.
- `sleepmode schedules set wake --when TIME` moves the wake while asleep (`07:00`, `7am` or ISO). The task is replaced and `wake_at` saved with the same session, so the keeper keeps running and the screens stay dark.
- `sleepmode schedules remove wake` deletes the task and clears `wake_at`; sleep mode stays on until input or a wake.
- `pause` and `resume` are refused (a one-time wake can't be paused).
- `set` and `remove` take the same lock as `sleep` and `wake` (below) and refuse, changing nothing, if they can't get it, if the state can't be read or saved, or if sleep mode isn't really on. They save the new wake time first and then change the task. If only the task fails, the new time stays (the keeper follows it) and the words say the screens may also come back at the old time.

Code: `src/sleepmode/schedules.py`, `src/sleepmode/control/wake_edit.py`.

## MCP tools (`mcp__sleepmode__*`)

| Tool | For |
|---|---|
| `sleep_mode_on(wake_at="")` | "sleep mode", "sleep mode until 7" |
| `sleep_mode_off()` | "good morning", "sleep mode off" |
| `sleep_mode_status()` | "is sleep mode on?" |

Details are in `src/sleepmode/mcp_server/README.md`.

## What sleep does

Sleep, wake and the wake-time changes run one at a time, across processes, under a lock on `.state/sleepmode.lock`. Sleep and the wake-time changes wait up to a minute for it, then refuse. A wake lights the screens at once, keeps them lit every 5 s while it waits (up to 4 minutes), and if the lock never comes does its work anyway.

The state file is the truth. Sleep mode is *really on* when the file says asleep and its keeper is alive. Sleep saves what it is about to do before doing it, so a wake after a crash knows what to undo.

1. **Finds the projector**: the display whose name contains the whiteboard's `[display] name_match`. With no name set (the default) or no match, there is no projector and every display is darkened. Set it to use one; it stays on.
2. **Saves its claim** in `.state/state.json`: the wake time, the projector and that the lights are going off. If that save fails, nothing has changed.
   **Then sets the wake task** (`Signal sleep mode wake`) if there's a wake time. It's a one-shot, per-user scheduled task that runs `wake` and replaces any earlier one. If it can't be set, that's a note and the wake time stays: the keeper wakes at it.
3. **Turns the RGB lights off** (`sleepmode.lighting`), backends in order:
   - **OpenRGB** puts every device it lists in its "Off" mode (or black). If its SDK server isn't running, sleep starts it (`OpenRGB.exe --server --startminimized`, in the tray) and leaves it running, since the server is OpenRGB's only memory of the lights. With no `day` profile it first saves the look as `sleepmode-before`.
   - **Windows Dynamic Lighting** is a stub for now (it does nothing yet).
   - **Your `off_commands`** come last.
   - It never powers off a USB port, and never saves to a device's own memory. Each backend gets 45 s (enough for OpenRGB to start and save a snapshot). One that overruns is abandoned and changes nothing after that, and a failure is a note, never an error.
   - This also comes before any screen goes dark, so a lighting step that hangs leaves them lit. It's before the keeper starts, too, so an input wake can't bring the lights back while they're still going off.
4. **Starts the keeper** (below), so it's watching input before anything goes dark. A sleep over a sleep keeps the one that's running.
5. **Turns every other monitor off** with DDC/CI (VCP 0xD6 = 4, "DPM off", through dxva2). After 2 s it reads the power mode back. DDC/CI writes get no reply, so only a monitor that reads back an off mode (2 to 5) counts as off. One that refuses the write, switches itself back on, reads back anything else, or can't be read back gets a borderless, topmost black window with no mouse pointer instead. Over a monitor that did go off, the black window is invisible.
6. **Asks the whiteboard for the night view**, always the night sky (see the contract below). The whiteboard daemon serves it. It's recorded as the night sky only if a board page really shows it (`GET /api/status`); otherwise (the daemon isn't running, or its kiosk has closed) the projector gets a black window, recorded as waiting for the whiteboard, and the keeper repairs it (below). That black window is only a stop-gap while the whiteboard is down or starting. A daemon that isn't running (no `daemon.json` with a live pid) gets started in the background (`uv run --project tools/whiteboard --frozen whiteboard serve`, logging to the whiteboard's `.state/daemon.log`); sleep doesn't wait for it. Once up, it opens on the night view by itself, since sleep mode is on. A start that fails is a note in the sleep result, never a failed sleep. Wake never starts it.
7. **Records it all** in `.state/state.json`, but only if the file still says this sleep is on and its keeper is alive; otherwise it wakes everything. The log is `.state/sleepmode.log`.

**The keeper** is a small background process. It has to still be running 2 s after it starts, or the sleep counts as failed. It holds `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)`, plus `ES_DISPLAY_REQUIRED` whenever there's a projector, so the display timeout can't switch it off. It also draws the black windows (as the state names them, so up to a second after step 7), keeps the projector dark (every 60 s it checks `GET /api/status`: if the night view isn't on a connected page it covers the projector with a black window, then asks for the night view again; if it's still not on a page it repairs the whiteboard, starting its daemon if it's down or asking it to reopen its kiosk with `POST /api/kiosk/open` if it's up, and uncovers the projector once the sky shows), wakes everything at the wake time in the state if the wake task hasn't 30 s after it, and on real keyboard or mouse use (media, volume, browser and launch keys don't count, nor does a few pixels of mouse jitter), after an 8 s grace period (it starts before the screens go dark). If the keeper itself fails, it wakes everything rather than leave the screens dark.

If a step after the claim fails (or you press Ctrl+C), sleep wakes everything back up, ends the keeper if it hangs on, and reports the error, so the screens are never left dark without a keeper. A sleep over a sleep that's on refuses before the claim without touching it.

`wake` undoes every step, even if the state file is missing:

- it sends DDC power-on to every monitor but the projector the sleep recorded (every monitor if none was recorded), so a monitor that went off over DDC always gets its power-on, even if the display list looks different now;
- it tells the whiteboard to leave the night view;
- it marks the state awake, so the keeper closes its black windows, releases the keep-awake and exits;
- it brings the lights back if the state says they're off: OpenRGB loads the `day` profile (else `sleepmode-before`), then your `restore_commands` run. A repeat wake leaves them be. A restore that failed in a way that may work later (an error, a timeout, a failed command) leaves them marked off, so `status` says so and the next `wake` tries again. If `sleepmode.toml` can't be read, wake still brings them back with the defaults (OpenRGB at its default path), and says so;
- it removes the wake task (only now, so a hung `schtasks` can't keep the black windows up);
- a keeper still running 5 s later is ended (that pid only, and only while its start time matches the recorded one, so a reused pid is left alone). This happens even if the state couldn't be marked awake, or Ctrl+C lands while `schtasks` runs.

## The whiteboard contract

The night view itself belongs to `tools/whiteboard`, whose daemon serves it. sleepmode only calls it, through the whiteboard daemon's existing authenticated loopback API:

- **Address and auth:** `http://127.0.0.1:<port>`, with the port from `tools/whiteboard/.state/daemon.json`. Each request carries `X-Signal-Token: <tools/whiteboard/.state/token>` and a JSON body, behind the daemon's usual request guard.
- **Starting and repairing it:** this client never starts the daemon itself; sleep and the keeper's night guard do (`start_whiteboard_if_down`). When it's not running, or answers 404 because it's an older daemon without the night routes, sleepmode logs it and uses a black window on the projector instead. A `daemon.json` whose `pid` has exited counts as not running straight away. The keeper retries the night view every 60 s.

### `POST /api/night/show`

Body: `{"seed": 20261019}`

- `seed` (int) is `YYYYMMDD` of the evening the night began; nights run noon to noon. The sky should be a pure function of the seed: a new sky each night, the same sky if it's shown twice in one night.
- The daemon switches the scene's view to `"night"`, a new value next to `"items"` and `"todo"`. It remembers the view that was showing, unless it's already in the night view (then it keeps the remembered one), and saves both in `scene.json` so a daemon restart stays in the night view.
- The reply is `{"ok": true, "view": "night", "previous_view": "items"}`. sleepmode only checks `"ok": true`.

### `POST /api/kiosk/open`

Body: `{}`. Reopens the whiteboard's projector kiosk (its Edge window) if no board page is connected, under the daemon's own retry backoff. The reply is `{"ok": true, "opened": bool}`; 409 when the whiteboard has no kiosk (no projector, or `launch_kiosk = false`). The keeper's night guard calls it when the daemon is up but nothing shows the night view.

### `POST /api/night/hide`

Body: `{}`

- It goes back to the remembered view and replies `{"ok": true, "view": "items"}` (or `"todo"`).
- Outside the night view it changes nothing and still replies `ok`, because `wake` calls it every time.

### While the night view shows (whiteboard side)

- **Dim:** a black background with faint stars, and nothing large or bright, since the projector lights the room. Keep peak brightness low, about 25% grey.
- **Cheap:** slow CSS or canvas animation at a low frame rate, so it can run all night.
- **Different every night**, from a seeded random generator: star field, a constellation or two, the moon phase for the date, the odd shooting star.
- **Nothing that flashes or wakes things:** pause the change watcher and board agent, the automatic re-align checks and marker flashes, and anything else that projects bright patterns.
- `GET /api/status` reports `"view": "night"`.

## Known limits

- **Not every display speaks DDC/CI.** One whose power-off can't be confirmed gets a black window instead: it's dark, but its backlight stays on. A DDC/CI setting in its on-screen menu may help.
- **Any typed key, mouse click or wheel turn wakes**, after the 8 s grace.
- **A mouse move only wakes when it's deliberate**: the cursor has to span 100 px across or down within 1.5 s (`[input] mouse_move_px` and `mouse_move_window_s` in `sleepmode.toml`). An optical mouse left alone twitches a pixel or two now and then, which used to wake sleep mode in the night. It's a span, not a path length, so jitter wobbling back and forth never adds up, while a quick shake or a short push of the mouse covers it at once. A slow drift (under about 67 px a second) doesn't count either. The log says `not waking for N small mouse move(s)` (at most once a minute) and `real input: the mouse moving` when one does wake it.
- **Media keys the hooks see don't wake it**, so Bluetooth glasses and headsets don't either (taking the glasses off sends a pause). That covers play/pause, stop, next and previous, mute and volume, and the browser and launch keys, the keyboard's own media keys and volume roller included. A button that arrives as a HID consumer report or `WM_APPCOMMAND` never reaches the keeper's hooks; it counts as missed input (below), so it takes 3 separate presses within 5 s to wake it. The log names each key it ignored (`not waking for media key(s) 0xb3`) and what did wake it (`real input: key 0x41`).
- **If the keyboard and mouse hooks can't be installed**, the keeper logs it once and falls back to watching for any input, so media keys wake it again. That's better than never waking.
- **Input the hooks miss takes a few presses.** Windows keeps input meant for an elevated (admin) window or the lock screen from a non-admin hook, and silently drops a hook that runs too slow. The keeper then sees only `GetLastInputInfo` move.
  - Each miss reinstalls the hooks, so after Windows drops one, the first key (or its own release) only reinstalls it and the next key wakes.
  - Three counted misses within 5 s count as real input and wake it. Misses under 1 s after a counted one count as that one, so a press and its release count once. So keys typed into an admin window wake it after 3 separate presses within 5 s, or about 2.5 s of steady typing or mouse movement. A headset button the hooks do see is never a miss.
- **Topmost windows opened later**, such as an Allow/Deny dialog or a notification, show above the black windows.
- **The display timeout is held off** whenever there's a projector, whether the sky or a black window covers it, so the projector never loses its signal and switches itself off.
- **If the whiteboard daemon is down when a wake runs**, it stays in the night view (saved in `scene.json`) until something takes it out; the whiteboard doesn't yet check sleepmode's state when it starts.
- **`SC_MONITORPOWER` isn't used.** It powers off every display, the projector included. Many projectors then show "No signal" or switch themselves off, and only the remote can bring them back.
- **Monitors that vanish when powered off:** a monitor that drops off the display list when powered off over DDC/CI can't be woken over DDC. `wake` says so: press its power button.
- **The wake task needs you logged in.** It runs only while you're logged on (no admin, no stored password).
- **A command asked for during another waits.** A wake shows the screens meanwhile. MCP servers already running keep the old code, without the lock, until their sessions restart.
- **Waking early:** a kill or a Task Scheduler failure after a wake time was dropped or moved later can leave the old task, which wakes the screens at the old time.
- **A save that fails during a wake** leaves the state saying asleep with no keeper (`status` says it was interrupted). The screens are lit; the next `wake` or `sleep` cleans up.
- **A kill or a failure while the lights are going off** leaves them off until the next `wake`; `status` says so. A wake that can't get the lock file still restores what it can, but leaves the lights marked as off, so the next `wake` that gets it restores them again.
- **Without a `day` profile,** a kill before the snapshot is saved, or a restore that keeps failing, can mean the next restore loads the previous snapshot.
- **A sleep keeps its projector.** One plugged in, or back under another name, during that sleep is darkened like any monitor at a second `sleep`. Wake, then sleep.
- **If that darkened projector then drops off the list again** before the wake, the wake can't power it on and says to press its power button; another `wake` once it's listed lights it.
- **A key, the wake time or the wake task just before a second `sleep` or a moved wake** still ends awake, though the command said otherwise.
- **A sleep killed while darkening, just after a wake that couldn't get the lock,** can leave monitors off with no keeper, so input doesn't light them; `sleepmode wake` does.
- **A keeper that hangs** (alive but stuck) can't wake on input or at the wake time, and a second `sleep` keeps it. The wake task and `sleepmode wake` still work.
- **Lights OpenRGB can't reach stay on**, such as some RAM and headsets. Use `off_commands` for anything with its own tool.
- **Restore means a profile.** OpenRGB can't read some devices' colours back, so wake loads `day`; change the look in OpenRGB's window (the tray icon) and save it as `day` again. Without a `day` profile, the snapshot can't bring back lights OpenRGB never set.
- **OpenRGB's I2C/SMBus warning** (about PawnIO) pops up each time its window starts, including when sleep starts the server. Dismiss it; OpenRGB 1.0 doesn't keep "Don't show this message again".
- **A vendor's own lighting app** may fight OpenRGB over the lights; stop it from starting on its own.
- **If the keeper is killed** (in Task Manager) while asleep, the PC isn't held awake and input doesn't wake the monitors that are off over DDC. `status` says so, and the wake task or `sleepmode wake` restores everything.

## Linux (Arch + Hyprland)

The commands, MCP tools, state file, wake behaviour and `schedules` contract are the same as on Windows.

### Setup

1. `setup sync sleepmode`. It needs Hyprland with its Lua config, systemd user services, and `tk` (for the black cover).
2. RGB lights (optional): `sudo pacman -S --needed openrgb`, log out and in, and save the daytime look as an OpenRGB profile named `day`. `[lighting] openrgb_path` overrides the `openrgb` found on PATH. With a `day` profile no OpenRGB server is needed. Without one, sleep touches the lights only if a running server (port 6742) can save their look first; otherwise it leaves them on and says to save a `day` profile.
3. Leave Hyprland's `misc:key_press_enables_dpms` and `mouse_move_enables_dpms` off (their default). With them on, a headset's play/pause or a 1 px nudge lights the screens, and sleep mode doesn't notice.

### What sleep does there

- Each monitor but the projector is turned off with Hyprland's dpms (`turned off`); one Hyprland doesn't report off gets a black window. The projector never gets dpms (it would lose its signal): it shows the night view, or a black window until it can.
- The wake time is a transient systemd timer (`signal-sleepmode-wake.timer`).
- The keeper is a user unit (`signal-sleepmode-keeper-<session>`) under `systemd-inhibit --what=sleep`, so the PC stays awake. It doesn't block idle, so hypridle still locks the screen.

### With hypridle

hypridle runs on during sleep mode, so the screen still locks. Its screens-off step and its `on-resume` would undo sleep mode: the first turns the projector off too, and the second lights the monitors at any input, a headset's play/pause included. Start both lines in your `hypridle.conf` with a test for the keeper unit, which only runs while sleep mode is on:

```
listener {
    timeout = 330
    on-timeout = systemctl --user -q is-active 'signal-sleepmode-keeper-*' || hyprctl dispatch 'hl.dsp.dpms({action = "off"})'
    on-resume = systemctl --user -q is-active 'signal-sleepmode-keeper-*' || hyprctl dispatch 'hl.dsp.dpms({action = "on"})'
}
```

Keep your own timeout and lines, and leave the lock listener as it is. Without hypridle there is nothing to do.

Two things the lines don't cover:

- If hypridle had already turned the screens off when sleep mode starts (an agent asks for it while you're away), the projector stays off until sleep mode ends.
- After a timed wake with nobody there, the screens stay on until you next use the keyboard or mouse and then leave it idle.

A Hyprland rule that holds off idle for fullscreen windows doesn't apply to sleepmode's black covers: they aren't in the fullscreen state. Their class is `Signal-sleepmode-cover-<output>`, so a rule of your own can match `^[Ss]ignal-sleepmode`.

### How the screens come back

Each of these works on its own:

1. **Input:** a Lua guard inside Hyprland turns every output on at a real key, click or deliberate move, even with a hung keeper; its event makes the keeper run the full wake. A config reload drops the guard, and the keeper puts it back.
2. **Wake time:** the systemd timer, independent of the keeper.
3. **`sleepmode wake`** (or "good morning") enables every output.
4. **The keeper dies:** the unit's `ExecStopPost` wakes that sleep.

### Limits

- Needs Hyprland with its Lua config. Anywhere else sleep refuses in words and changes nothing.
- A timer that can't be set leaves no timer (the earlier one is removed first); the keeper still wakes at the wake time.
- Typing sent by another program (`wtype`, `ydotool`) wakes it; on Windows it doesn't.
- A mouse move against the edge the pointer already touches doesn't count.
- A top bar on the projector shows above the cover until the night view is up.
- Mouse distance is in layout pixels, so on a scaled screen it takes a little more movement.

## Packages (`src/sleepmode/`)

| Package | Does |
|---|---|
| `config` | Paths, tunable values, the projector name match |
| `screens` | DDC/CI power (dxva2), black-window fallback, the projector split |
| `schedule` | Wake-time parsing, the one-shot scheduled task |
| `whiteboard_link` | The client side of the night view contract |
| `keeper` | The background process: keep-awake, black windows, wake on input |
| `control` | The sleep / wake / status state machine, its state file, the summaries |
| `lighting` | RGB lights off at sleep and back at wake: OpenRGB, Dynamic Lighting (stub), vendor commands |
| `shared` | Starting and watching processes (`popen_detached`, pid checks), Windows and Linux |
| `hyprland` | Linux: dpms screen power, the input guard, the projector cover |
| `systemd` | Linux: the wake timer and the keeper's unit |
| `mcp_server` | The `sleep_mode_*` MCP tools |

`wiring.py` builds the real parts and `cli.py` is the command line. Each package has a README. Monitor listing comes from the shared `packages/displays` (`signal_displays`).

## Dependencies

- `mcp==2.3.0`, for the MCP server (the same pin as the other tools).
- `signal-displays` (`packages/displays`, stdlib only), for monitor listing.
- `openrgb-python==0.3.8`, the client for OpenRGB's SDK server. It's GPL-3.0. It's installed from PyPI and not bundled; see the licence note in the root README.
- Everything else is the standard library (`ctypes`, `subprocess`, `threading`, `urllib`, `tomllib`).

## Tests

```
uv run pytest
```

They use fakes for the displays, DDC, the whiteboard (a fake daemon on a loopback port), Task Scheduler, OpenRGB's server, the keyboard and mouse hooks, and the keeper. No monitor or light is touched and no task is registered. The keeper tests start short-lived windowless processes of this venv's Python (two that sleep, which the backstop test ends, and one that exits at once). No real keeper runs.
