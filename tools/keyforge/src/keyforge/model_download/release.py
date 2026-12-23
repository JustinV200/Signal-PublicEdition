"""Where the trained model is published: the one place for its URL, version, sizes and hashes.

It is release v1.0.0 of github.com/JustinV200/Keystroke-Synthesizer. When a new model is
released, change only this file.
"""

from dataclasses import dataclass

VERSION = "v1.0.0"
BASE_URL = f"https://github.com/JustinV200/Keystroke-Synthesizer/releases/download/{VERSION}"


@dataclass(frozen=True)
class ModelFile:
    """One file of the model release: its name, exact size in bytes and sha256."""

    name: str
    size: int
    sha256: str


FILES = (
    ModelFile(
        "best_model.pt",
        738710562,
        "1090064562ca2482658272abc75566ca03b0c3dc2492dbf94f7a050861891878",
    ),
    ModelFile(
        "cont_stats.json",
        135,
        "3fceb7e4ae2f07bc26af68b1c4cc2400c42cee37dccf3e56e7d5c7902e87ea6c",
    ),
)
