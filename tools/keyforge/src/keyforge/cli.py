"""The `keyforge` command line.

    keyforge app                                      # the Tk window
    keyforge synth TEXTFILE [--out CSV]               # predicted timings to a CSV
    keyforge type TEXTFILE [--wpm N] [--countdown S]  # type it into the focused window
    keyforge check                                    # config and model files, no load;
                                                      # the last stdout line is JSON
    keyforge model download [--replace | --keep-existing]  # get the trained model (740 MB)

synth and type load the model on every run (about 10-30 s on CPU, depending on the
cache); the window loads it once.
Heavy imports (torch, Tk, pynput) happen inside the commands so --help stays fast.
"""

import argparse
import json
import sys
import time
from pathlib import Path

from keyforge.check import check_summary
from keyforge.config import (
    BASELINE_WPM,
    COUNTDOWN_SECONDS,
    OUTPUT_DIR,
    ConfigError,
    ModelFilesMissing,
    load_settings,
)
from keyforge.model_download import DownloadError, download_model

EXIT_FAILED = 1
EXIT_INTERRUPTED = 130
# Rows of the table synth prints as a preview.
_PREVIEW_ROWS = 5


def main(argv: list[str] | None = None) -> None:
    """Parse the arguments and run the command; config and file errors exit 1 with one line."""
    args = build_parser().parse_args(argv)
    try:
        args.handler(args)
    except KeyboardInterrupt:
        print("keyforge: stopped. Run the same command again to resume.", file=sys.stderr)
        sys.exit(EXIT_INTERRUPTED)
    except (ConfigError, ModelFilesMissing, DownloadError, OSError, ValueError) as error:
        print(f"keyforge: {error}", file=sys.stderr)
        sys.exit(EXIT_FAILED)


def build_parser() -> argparse.ArgumentParser:
    """The argument parser for app, synth, type, check and model download."""
    parser = argparse.ArgumentParser(
        prog="keyforge", description="Human-like keystroke timings from text."
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("app", help="open the KeyForge window").set_defaults(handler=_run_app)

    synth = commands.add_parser("synth", help="predict keystroke timings to a CSV")
    synth.add_argument("textfile", type=Path)
    synth.add_argument("--out", type=Path, help="CSV path (default: output/<textfile name>.csv)")
    synth.set_defaults(handler=_run_synth)

    type_ = commands.add_parser("type", help="type the text into the focused window")
    type_.add_argument("textfile", type=Path)
    type_.add_argument("--wpm", type=int, default=int(BASELINE_WPM), help="replay speed")
    type_.add_argument(
        "--countdown", type=int, default=COUNTDOWN_SECONDS, help="seconds to focus the target"
    )
    type_.set_defaults(handler=_run_type)

    # setup's verify: quick and read-only, so it never loads the model.
    check = commands.add_parser("check", help="check the config and the model files are there")
    check.set_defaults(handler=_run_check)

    model = commands.add_parser("model", help="get the trained model")
    model_commands = model.add_subparsers(dest="model_command", required=True)
    download = model_commands.add_parser(
        "download", help="download the trained model (about 740 MB) into the model folder"
    )
    download.add_argument(
        "--replace", action="store_true", help="overwrite a different model that is already there"
    )
    download.add_argument(
        "--keep-existing",
        action="store_true",
        help="if a model is already there, keep it and finish (setup uses this)",
    )
    download.set_defaults(handler=_run_download)
    return parser


def _run_download(args: argparse.Namespace) -> None:
    """Download the model files into the configured model_dir."""
    download_model(
        load_settings().model_dir, replace=args.replace, keep_existing=args.keep_existing
    )


def _run_check(_args: argparse.Namespace) -> None:
    """Print the summary as the last stdout line; exit 1 unless KeyForge can run."""
    code, summary = check_summary()
    print(json.dumps(summary))
    if code:
        sys.exit(code)


def _run_app(_args: argparse.Namespace) -> None:
    from keyforge.ui import KeyForgeApp

    KeyForgeApp(load_settings()).mainloop()


def _run_synth(args: argparse.Namespace) -> None:
    keystrokes = _predict_file(args.textfile)
    out = args.out or OUTPUT_DIR / f"{args.textfile.stem}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    keystrokes.to_csv(out, index=False)
    print(f"Saved predicted keystroke CSV: {out}")
    print(keystrokes.head(_PREVIEW_ROWS))


def _run_type(args: argparse.Namespace) -> None:
    from keyforge.replay import type_keystrokes

    keystrokes = _predict_file(args.textfile)
    for seconds_left in range(args.countdown, 0, -1):
        print(f"Typing in {seconds_left}... (click target window now)", flush=True)
        time.sleep(1)
    print("Typing...", flush=True)
    type_keystrokes(keystrokes, args.wpm, load_settings().passive_layers)
    print("Done typing.")


def _predict_file(textfile: Path):
    """Load the model and predict keystrokes for the file's text (a pandas DataFrame)."""
    settings = load_settings()
    # Fail on missing model files before reading text or importing torch.
    settings.require_model_files()
    text = textfile.read_text(encoding="utf-8")

    from keyforge.synth import load_model, predict_keystrokes

    print("Loading model...", flush=True)
    bundle = load_model(settings)
    print(f"Synthesizing keystrokes for {len(text.strip())} characters", flush=True)
    return predict_keystrokes(text, bundle)
