"""Build and parse the fields of an `intent` item (start and end).

Peer text is untrusted: a record that fails any check is refused whole with IntentError.
"""

import unicodedata
from collections.abc import Sequence

from signal_rooms.checks import CheckError, check_object, hex_field, list_field, one_of, text_field
from signal_rooms.code.intents.model import Intent, IntentEnd, IntentError, IntentRecord
from signal_rooms.code.repos.patterns import path_segments

MAX_PATHS = 64
MAX_PATH_CHARS = 400
MAX_TASK_CHARS = 200
MAX_BRANCH_CHARS = 200
_BRANCH_SHAPE = r"[A-Za-z0-9._/-]+"


def _branch_check(value: object) -> str | None:
    """Branch text: safe characters, no '..', not starting with '-' or '/'."""
    problem = text_field(MAX_BRANCH_CHARS, _BRANCH_SHAPE)(value)
    if problem:
        return problem
    # text_field already proved it's a str.
    if ".." in str(value) or str(value).startswith(("-", "/")):
        return "isn't a plain branch name"
    return None


def display_path(path: str) -> str | None:
    """The NFC path without one trailing '/', or None when it isn't a shareable repo path."""
    if len(path) > MAX_PATH_CHARS:
        return None
    path = unicodedata.normalize("NFC", path)
    path = path[:-1] if path.endswith("/") else path
    return path if path_segments(path) is not None else None


def _path_check(value: object) -> str | None:
    """One path (or folder with a trailing '/') that passes the sharing path rules."""
    if not isinstance(value, str) or display_path(value) is None:
        return "isn't a plain repo-relative path"
    return None


_START = {
    "intent": one_of("start"),
    "repo": hex_field(16),
    "branch": _branch_check,
    "paths": list_field(_path_check, MAX_PATHS, min_items=1, unique=True),
    "task": text_field(MAX_TASK_CHARS),
}
_END = {"intent": one_of("end"), "start": hex_field(64)}


def start_fields(repo: str, branch: str, paths: Sequence[str], task: str) -> dict:
    """The item fields for a start intent.

    Raises:
        IntentError: any field is malformed (same rules as parsing).
    """
    fields = {"intent": "start", "repo": repo, "branch": branch, "paths": list(paths), "task": task}
    _validate(fields, _START)
    return fields


def end_fields(start: str) -> dict:
    """The item fields ending the start item whose hash is `start`.

    Raises:
        IntentError: `start` isn't a 64-character hex hash.
    """
    fields = {"intent": "end", "start": start}
    _validate(fields, _END)
    return fields


def _validate(fields: dict, schema: dict) -> None:
    """Check `fields` against `schema` with exact keys; IntentError in words on failure."""
    try:
        check_object(fields, schema, what="intent")
    except CheckError as error:
        raise IntentError(str(error)) from error
    if schema is _START:
        # "src" and "src/" (or "SRC/a" and "src/a") are the same path once matched.
        forms = {path_segments(display_path(path) or "") for path in fields["paths"]}
        if len(forms) != len(fields["paths"]):
            raise IntentError("intent: paths: has repeated paths")


def parse_intent(record: IntentRecord) -> Intent | IntentEnd:
    """Parse an accepted item into an Intent or IntentEnd.

    Raises:
        IntentError: the fields are missing, extra, malformed or unsafe; nothing is half-used.
    """
    fields = dict(record.fields)
    kind = fields.get("intent")
    if kind not in ("start", "end"):
        raise IntentError("intent: must be 'start' or 'end'")
    if kind == "end":
        _validate(fields, _END)
        return IntentEnd(record.author, record.hash, record.ts, fields["start"])
    _validate(fields, _START)
    paths = tuple(display_path(path) or "" for path in fields["paths"])
    return Intent(
        record.author,
        record.hash,
        record.ts,
        fields["repo"],
        fields["branch"],
        paths,
        fields["task"],
    )
