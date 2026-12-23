"""signal_rooms.code.repos: linked repos and the sharing rules for what may leave this machine."""

from signal_rooms.code.repos.errors import RepoError
from signal_rooms.code.repos.in_force import links_in_force
from signal_rooms.code.repos.linking import LinkTarget, link_repo, set_rules, unlink_repo
from signal_rooms.code.repos.links import LINKS_FILE_NAME, LinkedRepo, RepoRules, load_links
from signal_rooms.code.repos.patterns import BUILTIN_EXCLUDES, path_segments
from signal_rooms.code.repos.remote_url import remote_key, repo_id, strip_credentials
from signal_rooms.code.repos.sharing import effective_excludes, is_branch_shared, is_shared

__all__ = [
    "LINKS_FILE_NAME",
    "BUILTIN_EXCLUDES",
    "LinkTarget",
    "LinkedRepo",
    "RepoError",
    "RepoRules",
    "effective_excludes",
    "is_branch_shared",
    "is_shared",
    "link_repo",
    "links_in_force",
    "load_links",
    "path_segments",
    "remote_key",
    "repo_id",
    "set_rules",
    "strip_credentials",
    "unlink_repo",
]
