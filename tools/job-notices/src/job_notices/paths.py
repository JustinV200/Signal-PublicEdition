"""Where job-notices reads and writes. Everything written is gitignored."""

from pathlib import Path

# This file is <repo>/tools/job-notices/src/job_notices/paths.py.
TOOL_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = Path(__file__).resolve().parents[4]
PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
STATE_DIR = TOOL_DIR / ".state"
BRIEF_STATE_DIR = REPO_ROOT / "tools" / "brief" / ".state"
JOB_SEARCH_DIR = REPO_ROOT / "life" / "areas" / "job-search"
