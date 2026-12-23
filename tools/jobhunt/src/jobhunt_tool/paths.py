"""Where jobhunt's files live. Tests point these constants at a tmp folder."""

from pathlib import Path

# This file is <repo>/tools/jobhunt/src/jobhunt_tool/paths.py.
TOOL_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = Path(__file__).resolve().parents[4]
CONFIG_PATH = TOOL_DIR / "config.toml"
EXAMPLE_PATH = TOOL_DIR / "config.example.toml"
LOGS_DIR = TOOL_DIR / ".logs"
JOB_SEARCH_DIR = REPO_ROOT / "life" / "areas" / "job-search"
NOTES_PATH = JOB_SEARCH_DIR / "run-notes.jsonl"
ATTACH_DIR = JOB_SEARCH_DIR / "attachments"
APPLICATIONS_PATH = JOB_SEARCH_DIR / "applications.csv"
PROFILE_PATH = JOB_SEARCH_DIR / "profile.md"
QUESTIONS_PATH = JOB_SEARCH_DIR / "questions.jsonl"
STATE_DIR = TOOL_DIR / ".state"
QUESTIONS_LOCK = STATE_DIR / "questions.lock"
# The same folder signal_brief defaults to; named here so tests redirect it.
BRIEF_STATE_DIR = REPO_ROOT / "tools" / "brief" / ".state"
