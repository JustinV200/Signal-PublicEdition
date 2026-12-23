<p align="center">
  <img src="assets/keyforge-runescape.svg" alt="KeyForge" width="800">
</p>

# keyforge

KeyForge turns text into human-like keystroke timings. A trained DeBERTa model predicts each character's `DwellTime`, `FlightTime` and `typing_speed` (ms). You can save them as a CSV or have KeyForge type the text into whatever window has focus. This is a port of the KeyForge desktop app, with its inference and replay timing unchanged. Standalone uv project, Python 3.12.

**Get the trained model with one command:** `keyforge model download` (about 740 MB, release v1.0.0 of github.com/JustinV200/Keystroke-Synthesizer; setup offers it as a step). Until the model is there `keyforge check` fails and nothing can be generated. You can use your own trained model instead: put it where KeyForge looks (see [Config](#config)).

## Files
- `src/keyforge/cli.py`: the `keyforge` command (`app`, `synth`, `type`, `check`, `model download`).
- `src/keyforge/model_download/`: `release.py` (the URL, version, sizes and sha256 of the model files: the one place to change) and `fetch.py` (the download, standard library only) and `lock.py` (one download of a file at a time). `--keep-existing` finishes quietly if a model is already there.
- `src/keyforge/check.py`: `check`'s summary (no torch): `{words, fix, command, model_dir, users_dir, model_files, tokenizer_cached, adapters, output_dir}`, e.g. `ready: model 739 MB, 2 adapters`. Exit 0 only when both model files exist; a config that doesn't load prints only `words`, `fix` and `command`, exit 1.
- `src/keyforge/config/`: `paths.py` (tool folder, `.state/keyforge.toml`, `output/`), `constants.py` (model settings, feature bounds, WPM range, countdown; these must match training) and `settings.py` (reads the toml, plus the one-line missing-model error).
- `src/keyforge/synth/`: `model.py` (the network, layer for layer the same as the checkpoint), `load.py` (tokenizer, checkpoint and stats, loaded once), `predict.py` (text to a timing table: samples each character from the predicted Gaussian and clamps it to the bounds) and `adapters.py` (per-user adapters).
- `src/keyforge/replay/`: public API `type_keystrokes` and `TypingUnavailable`. `typing.py` (picks how to type, by platform and focused window), `player.py` (the TypeIt replay loop, through pynput), `keys.py` (space, newline and tab map to pynput keys), `wtype.py` (the same timings through `wtype`, for native Wayland windows) and `hyprland.py` (the focused window and the key-repeat delay).
- `src/keyforge/ui/`: the Tk window. `app.py` (Generate and model load), `user_selector.py` (the User list), `typeit.py` (WPM slider, countdown, TypeIt) and `csv_download.py` (the Download CSV dialog).
- `keyforge.example.toml`: the config template.
- `assets/`: the README header from the original app.
- `tests/`: settings and the missing-model error, `check`, plus the replay schedules with WPM scaling and key mapping, and how typing is picked (fake keyboard and `wtype`, no model).

## Use
From the repo root:
```powershell
setup sync keyforge                                                  # once, and after dependency changes
uv run --project tools/keyforge keyforge app                         # the window
uv run --project tools/keyforge keyforge synth notes.txt             # -> tools/keyforge/output/notes.csv
uv run --project tools/keyforge keyforge synth notes.txt --out x.csv
uv run --project tools/keyforge keyforge type notes.txt --wpm 60 --countdown 5
uv run --project tools/keyforge keyforge model download              # the trained model into model_dir
uv run --project tools/keyforge keyforge check                       # config and model files there (setup's verify); last stdout line is a JSON summary
uv run --project tools/keyforge pytest tools/keyforge/tests -q
```
- **Window:** type text, then **Generate Keystrokes**. Then either **Download CSV** (defaults to `output/keystrokes.csv`) or **TypeIt**, which counts down 3 s so you can click into the target window and then types. The model loads once when the window opens. Choose an adapter under **User** if you have one.
- **synth** and **type** load the model every time they run, which takes about 10-30 s on CPU, depending on the cache. Text past what 512 tokens cover is cut off, as in the original. Each run samples new timings.
- **type** presses real keys at the OS level, so the target window must have focus the whole time.
- **Speed:** the model's timings are about 40 WPM, an average typist. Replay multiplies every delay by `40 / wpm`, so 80 is twice as fast and 20 twice as slow. Keys are held for at least 1 ms. The window's slider goes from 20 to 200 WPM. The CSV is always the raw prediction. If pynput can't press a character (some non-ASCII), it types the character instead.

## Linux (Arch + Hyprland)
```bash
sudo pacman -S --needed wtype gcc          # wtype types; gcc builds pynput's evdev
uv sync --project tools/keyforge --frozen  # CPU torch, no nvidia packages
```
Run `keyforge model download` (it fills `~/.local/share/keyforge/Model`), or put your own trained model's files there. Adapters go in `~/.local/share/keyforge/users`; set the folders in `.state/keyforge.toml` to move them.

How it types depends on the window that has focus when typing starts:
- **Native Wayland windows:** through `wtype`, any Unicode text.
- **XWayland (X11) windows, including KeyForge's own:** through pynput, **ASCII only**. Text with other characters (curly quotes, dashes, accents) is refused up front, naming them.
- **Other Wayland compositors** are refused. An X11 session uses pynput, as on Windows.

Before every key, KeyForge asks Hyprland where it would go, and stops with a message if:
- focus moved to another window, or no window has it;
- the screen is locked;
- anything else is open over the windows on any monitor (a launcher, a menu, an on-screen display), because it may have the keyboard. Bars and notification popups in `passive_layers` are let through.
- Hyprland's reply can't be read.

The check takes about 4 ms a key. A launcher that opens in the instant between the check and the key can still get that one key.

## Config
`.state/keyforge.toml` is optional and gitignored. Copy `keyforge.example.toml` to make it. Relative paths resolve against `tools/keyforge`.
- The keys can be set with `setup config keyforge --set model_dir=...` once the file exists (run `setup config keyforge` or copy the example to `.state/keyforge.toml` first; an optional step in setup; the file is `tools/keyforge/.state/keyforge.toml`).
- `model_dir`: holds `best_model.pt` (about 740 MB) and `cont_stats.json`. `keyforge model download` puts them here; or put your own trained model's files here. They never go in this repo. By default it's `%LOCALAPPDATA%\keyforge\Model` (on Linux, `~/.local/share/keyforge/Model`). If either file is missing, you get one line naming the folder to put them in.
- `users_dir`: per-user adapters, as `<name>/adapter.pt`, from fine-tuning the trained model. By default it's `%LOCALAPPDATA%\keyforge\users` (on Linux, `~/.local/share/keyforge/users`). The window creates it if it doesn't exist.
- `passive_layers` (Linux): layer namespaces that may stay open while typing. The default is `waybar`, `notifications` (mako and dunst) and `swaync-notification-window`. Your own list replaces it, so keep the ones you use.

The `microsoft/deberta-v3-base` tokenizer and encoder come from the Hugging Face cache, and are downloaded on the first run if they aren't there.

## GPU
The synced torch is the CPU build, on Windows and on Linux. For CUDA, install a CUDA build of the same version into the tool's venv, for example `uv pip install --python tools/keyforge/.venv "torch==2.11.0+cu128" --index-url https://download.pytorch.org/whl/cu128` (name the `+cu128`: the installed CPU build already satisfies `torch==2.11.0`), and use `uv run --no-sync` so the next run doesn't put the CPU build back. KeyForge uses CUDA by itself when it can find it.

## Depends on
`uv`, the model files above (`keyforge model download`, or your own trained model), and pinned PyPI packages: torch, transformers, sentencepiece and protobuf (the DeBERTa-v3 tokenizer), pandas, numpy, and pynput (key presses). Keep them at the versions the model was trained with. Linux also needs the system packages `wtype` and `gcc`. It uses no other Signal tool or package.
