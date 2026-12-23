"""`keyforge check`'s summary: config, model files, adapters and the output folder, no model load.

Imports only keyforge.config (no torch), so it answers in well under a second. The console's
KeyForge page and setup's verify read the JSON this builds (cli.py prints it).
"""

import os
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from keyforge.config import (
    BASE_MODEL,
    CHECKPOINT_NAME,
    CONFIG_FILE,
    OUTPUT_DIR,
    STATS_NAME,
    ConfigError,
    load_settings,
)

BYTES_PER_MB = 1_000_000
MAX_WORDS_CHARS = 200
ADAPTER_NAME = "adapter.pt"
CONFIG_FIX = (
    "Fix tools/keyforge/.state/keyforge.toml (see keyforge.example.toml), then check again."
)


def check_summary(path: Path | None = None) -> tuple[int, dict[str, Any]]:
    """Check the config and the model files.

    Args:
        path: The keyforge.toml to read (default: the real one).

    Returns:
        (exit code, summary). Exit 0 only when both model files exist. A config that
        doesn't load gives exit 1 and a summary of only words, fix and command.
    """
    try:
        settings = load_settings(path or CONFIG_FILE)
    except ConfigError as error:
        words = " ".join(str(error).split())[:MAX_WORDS_CHARS]
        return 1, {"words": words, "fix": CONFIG_FIX, "command": None}
    model_files = {
        CHECKPOINT_NAME: _size(settings.checkpoint_path),
        STATS_NAME: _size(settings.stats_path),
    }
    adapters = _adapters(settings.users_dir)
    words, fix = _verdict(model_files, adapters, settings.model_dir)
    summary = {
        "words": words,
        "fix": fix,
        "command": None,
        "model_dir": str(settings.model_dir),
        "users_dir": str(settings.users_dir),
        "model_files": model_files,
        "tokenizer_cached": _tokenizer_cached(),
        "adapters": adapters,
        "output_dir": str(OUTPUT_DIR),
    }
    return (0 if fix is None else 1), summary


def _verdict(
    model_files: dict[str, int | None], adapters: list[dict[str, Any]], model_dir: Path
) -> tuple[str, str | None]:
    """The words and the fix (None when ready)."""
    for name, size in model_files.items():
        if size is None:
            files = f"{CHECKPOINT_NAME} and {STATS_NAME}"
            fix = (
                "Run: uv run --project tools/keyforge keyforge model download. Or put your own "
                f"{files} in {model_dir} (or set model_dir in Settings)."
            )
            return f"{name} not found (no model downloaded yet)", fix
    # TypeIt types into Wayland windows with wtype.
    if sys.platform == "linux" and shutil.which("wtype") is None:
        return "wtype not found", "sudo pacman -S wtype"
    megabytes = round((model_files[CHECKPOINT_NAME] or 0) / BYTES_PER_MB)
    noun = "adapter" if len(adapters) == 1 else "adapters"
    return f"ready: model {megabytes} MB, {len(adapters)} {noun}", None


def _size(path: Path) -> int | None:
    """The file's size in bytes, or None when it isn't a file."""
    try:
        return path.stat().st_size if path.is_file() else None
    except OSError:
        return None


def _adapters(users_dir: Path) -> list[dict[str, Any]]:
    """Each <users_dir>/<name>/adapter.pt as {name, bytes, modified}, in name order."""
    try:
        names = sorted(entry.name for entry in users_dir.iterdir() if entry.is_dir())
    except OSError:
        return []
    found = []
    for name in names:
        try:
            info = (users_dir / name / ADAPTER_NAME).stat()
        except OSError:
            continue
        modified = datetime.fromtimestamp(info.st_mtime).astimezone().isoformat()
        found.append({"name": name, "bytes": info.st_size, "modified": modified})
    return found


def _tokenizer_cached() -> bool:
    """Whether the base model's files are in the Hugging Face hub cache."""
    if "HF_HUB_CACHE" in os.environ:
        hub = Path(os.environ["HF_HUB_CACHE"])
    elif "HF_HOME" in os.environ:
        hub = Path(os.environ["HF_HOME"]) / "hub"
    else:
        hub = Path.home() / ".cache" / "huggingface" / "hub"
    return (hub / f"models--{BASE_MODEL.replace('/', '--')}").is_dir()
