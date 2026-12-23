"""A made-up LM Studio folder: small GGUF files, settings.json and a fake `lms` program.

studio = FakeStudio(tmp_path, monkeypatch)
studio.add("m-heretic", {"m.gguf": 40}, publisher="someone")
studio.fields  # what the stand-in's LmStudio(...) has to say to agree with `lms ls`
"""

import json
import sys
from pathlib import Path

import pytest

from claude_sessions.models.pins import lm_studio

PROGRAM = """import pathlib, sys
here = pathlib.Path(__file__).parent
sys.stdout.write((here / (sys.argv[1] + ".json")).read_text(encoding="utf-8"))
"""
FACTS = {"publisher": "someone", "arch": "examplearch", "quantization": "Q4_K_M"}
CONTEXT = 4096


class FakeStudio:
    """The folder under `root`, which `pins.lm_studio` is pointed at.

    Attributes:
        models: The downloads folder.
        rows: What `lms ls --json` prints.
        fields: /api/v0/models extras by id, agreeing with `rows`.
    """

    def __init__(self, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.home = root / "home" / ".lmstudio"
        self.models = root / "home" / "downloads"
        self.rows: list[dict] = []
        self.fields: dict[str, dict] = {}
        (self.home / "bin").mkdir(parents=True)
        self.models.mkdir()
        (self.home / "bin" / "lms.py").write_text(PROGRAM, encoding="utf-8")
        settings = {"downloadsFolder": str(self.models), "token": "not read"}
        (self.home / "settings.json").write_text(json.dumps(settings), encoding="utf-8")
        self.loaded([])
        monkeypatch.setattr(lm_studio, "_home", lambda: root / "home")
        monkeypatch.setattr(
            lm_studio, "_command", lambda home: [sys.executable, str(home / "bin" / "lms.py")]
        )

    def add(
        self, model_id: str, files: dict[str, int], publisher: str = "someone", repo: str = "r"
    ) -> Path:
        """Write the files (name: size) and list the model; the first one is the main file."""
        folder = self.models / publisher / repo
        folder.mkdir(parents=True, exist_ok=True)
        for name, size in files.items():
            (folder / name).write_bytes(b"GGUF" + b"x" * (size - 4))
        self.rows.append(
            {
                "modelKey": model_id,
                "publisher": publisher,
                "architecture": FACTS["arch"],
                "quantization": {"name": FACTS["quantization"]},
                "maxContextLength": CONTEXT,
                "format": "gguf",
                "path": f"{publisher}/{repo}/{next(iter(files))}",
                "sizeBytes": sum(files.values()),
                "deviceIdentifier": None,
            }
        )
        self.fields[model_id] = FACTS | {"publisher": publisher, "max_context_length": CONTEXT}
        self.write()
        return folder

    def write(self) -> None:
        """Save `rows` as the program's answer."""
        (self.home / "bin" / "ls.json").write_text(json.dumps(self.rows), encoding="utf-8")

    def loaded(self, rows: list[dict]) -> None:
        """What `lms ps --json` prints."""
        (self.home / "bin" / "ps.json").write_text(json.dumps(rows), encoding="utf-8")
