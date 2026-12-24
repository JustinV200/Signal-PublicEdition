"""Public API of claude_sessions.repos: find local git repos and their Claude Code transcripts."""

from claude_sessions.repos.claude_projects import default_projects_dir, has_transcript
from claude_sessions.repos.containment import (
    RepoNotFoundError,
    RepoOutsideRootsError,
    is_within,
    require_inside_roots,
)
from claude_sessions.repos.discovery import Repo, find_repos, is_git_repo
from claude_sessions.repos.resolve import (
    locate_repo,
    looks_like_path,
    resolve_repo,
)
from claude_sessions.repos.room_sessions import RoomAnswer, room_answer
from claude_sessions.repos.subagent_log import PAGE_BYTES, SubagentLog, find_subagent_log, read_page
from claude_sessions.repos.subagent_transcripts import (
    MAX_SUBAGENT_STEPS,
    MAX_SUBAGENTS,
    SUBAGENT_TOOLS,
    SubagentTranscript,
    read_subagent_transcripts,
    shrink_step,
)
from claude_sessions.repos.transcript_turns import ConversationTurns, read_conversation_turns
from claude_sessions.repos.transcripts import (
    TranscriptSummary,
    find_transcript_cwd,
    list_transcripts,
)

__all__ = [
    "ConversationTurns",
    "read_conversation_turns",
    "RoomAnswer",
    "room_answer",
    "PAGE_BYTES",
    "MAX_SUBAGENTS",
    "MAX_SUBAGENT_STEPS",
    "SUBAGENT_TOOLS",
    "SubagentLog",
    "SubagentTranscript",
    "Repo",
    "RepoNotFoundError",
    "RepoOutsideRootsError",
    "TranscriptSummary",
    "default_projects_dir",
    "find_repos",
    "find_subagent_log",
    "find_transcript_cwd",
    "has_transcript",
    "is_git_repo",
    "is_within",
    "list_transcripts",
    "locate_repo",
    "looks_like_path",
    "require_inside_roots",
    "read_page",
    "read_subagent_transcripts",
    "resolve_repo",
    "shrink_step",
]
