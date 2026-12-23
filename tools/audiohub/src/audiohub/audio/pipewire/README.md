# audiohub.audio.pipewire

Linux only: talks to PipeWire's PulseAudio server with `pactl`, for the device list and for ducking.

## Public API (`from audiohub.audio.pipewire import ...`)

- `run_pactl(*args) -> str`: runs `pactl` without `DISPLAY` (it hangs with an X server that doesn't answer) and kills it after 1 s.
- `list_objects(kind) -> list[dict]`: `pactl -f json list <kind>`.
- `list_pipewire_devices() -> list[DeviceInfo]`: sinks, then sources, without the sinks' monitors.
- `PactlError`: pactl is missing, hangs, fails or prints something unreadable.

## Files

| File | Contents |
|---|---|
| `pactl.py` | runs `pactl` with a time limit |
| `devices.py` | the device list |

## Dependencies

- Programs: `pactl` (`pipewire-pulse`).
- Inside audiohub: `audiohub.audio.devices` (`DeviceInfo`), `audiohub.audio.device_names` (hint names).
