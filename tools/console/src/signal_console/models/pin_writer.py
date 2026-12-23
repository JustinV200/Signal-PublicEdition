"""Approve or remove the pin of an abliterated model's file in model-settings.json.

The pin itself (paths and hashes) comes from the sessions daemon, never from the page.
"""

from pathlib import Path

from signal_console.models.choices_writer import ChoiceRefused, table, update_choices

# What the owner saw no longer matches what the daemon found.
STALE_WORDS = "The file was checked again since you looked. Read it and answer again."
UPLOADER_WORDS = "Say who made it."
MAX_UPLOADER_CHARS = 100


def write_pin(
    path: Path, model: str, entry: dict, *, sha256: object, uploader: object, lock: Path
) -> None:
    """Save `entry` as `model`'s pin.

    Args:
        path: The settings file.
        model: "local/<id>", already checked.
        entry: The daemon's pin.
        sha256: The hash the page showed (unchecked).
        uploader: What the owner typed, used only when the server named nobody (unchecked).
        lock: Held while the file is read and written.

    Raises:
        ChoiceRefused: The page showed another file, or nobody is named.
    """
    files = entry.get("files")
    shown = files[0]["sha256"] if files else entry.get("digest")
    if not shown or sha256 != shown:
        raise ChoiceRefused(STALE_WORDS)
    if not entry.get("uploader"):
        entry = entry | {"uploader": _typed(uploader)}

    def change(data: dict) -> None:
        table(table(data, "abliterated"), "pins")[model] = entry

    update_choices(path, change, lock=lock)


def remove_pin(path: Path, model: str, *, lock: Path) -> None:
    """Forget the pin, and any "Version new agents get" that named it."""

    def change(data: dict) -> None:
        settings = table(data, "abliterated")
        table(settings, "pins").pop(model, None)
        variant = table(settings, "variant")
        for normal in [normal for normal, use in variant.items() if use == model]:
            del variant[normal]

    update_choices(path, change, lock=lock)


def _typed(uploader: object) -> str:
    name = uploader.strip() if isinstance(uploader, str) else ""
    if not name or len(name) > MAX_UPLOADER_CHARS or not name.isprintable():
        raise ChoiceRefused(UPLOADER_WORDS)
    return name
