"""Tool skills: skills a tool ships in tools/<id>/skills/<name>/ (registry `skills`).

While the tool is done and Active, `setup wire` copies each into the user's own
~/.claude/skills/<name>/ (not the repo: manager worktrees don't get gitignored repo files,
and Claude Code and the console already read the user folder). The consent page names the
skill, which is the approval: it is checked-in Signal code, so it skips the console's
quarantine and desktop Approve, which guard outside content. The ledger records the sha256
of each copy setup wrote; a copy is refreshed, or removed with the tool, only while it still
hashes to that record, so a skill of that name the user made or changed is never touched.

Public API: write_skills (install/refresh/remove, install.py), skill_hint (status words,
hint.py), SkillFilesError, USER_SKILLS. Callers read `skills.USER_SKILLS` at call time
(never `from ... import USER_SKILLS`) so tests can patch it.
"""

from pathlib import Path

from signal_setup.wiring.skills.files import SkillFilesError
from signal_setup.wiring.skills.hint import skill_hint
from signal_setup.wiring.skills.install import write_skills

USER_SKILLS = Path.home() / ".claude" / "skills"

__all__ = ["USER_SKILLS", "SkillFilesError", "skill_hint", "write_skills"]
