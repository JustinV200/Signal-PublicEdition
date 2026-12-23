"""Where an import comes from: a local folder, or an https git URL.

Both read the skill into a snapshot and end in `admit`, which checks it and puts it in
quarantine. Make one with Claude imports its draft as a folder.
"""

from signal_console.skills.imports.sources.admit import ImportRequest, admit
from signal_console.skills.imports.sources.folder import import_folder
from signal_console.skills.imports.sources.git import GitRunner, check_url, import_git, run_git
from signal_console.skills.imports.sources.names import refuse_more_than_a_skill, skill_text

__all__ = [
    "GitRunner",
    "ImportRequest",
    "admit",
    "check_url",
    "import_folder",
    "import_git",
    "refuse_more_than_a_skill",
    "run_git",
    "skill_text",
]
