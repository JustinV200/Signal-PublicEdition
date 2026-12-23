"""The resume Select's list: `none`, then the `.docx` names in the job-search resume folder.

Names only: no file is ever opened. Word's `~$` lock files are skipped.
"""

from pathlib import Path
from typing import Any

from signal_console.server.tool_pages.frame import ToolReadError

RESUME_FOLDER = ("life", "areas", "job-search", "resume")
NONE_OPTION = {"value": "none", "label": "none (no resume tailoring file)", "group": ""}
NOT_IN_FOLDER = "not in the resume folder"
UNREADABLE = "the resume folder couldn't be read"
LOCK_PREFIX = "~$"


def read_resume_options(repo_root: Path) -> dict[str, Any]:
    """`{options, missing, empty}` for the Resume Word file Select (`none` alone: no folder).

    Raises:
        ToolReadError: The folder exists but can't be listed.
    """
    folder = repo_root.joinpath(*RESUME_FOLDER)
    names: list[str] = []
    if folder.is_dir():
        try:
            names = [
                entry.name
                for entry in folder.iterdir()
                if entry.suffix.lower() == ".docx"
                and not entry.name.startswith(LOCK_PREFIX)
                and entry.is_file()
            ]
        except OSError as error:
            raise ToolReadError(UNREADABLE) from error
    options = [
        NONE_OPTION,
        *({"value": n, "label": n, "group": ""} for n in sorted(names, key=str.lower)),
    ]
    return {"options": options, "missing": NOT_IN_FOLDER, "empty": ""}
