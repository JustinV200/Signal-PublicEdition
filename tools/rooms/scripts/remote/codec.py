"""One JSON line per message on the pipe between a proof run and its agent on another PC.

Used by both ends (pipe.py and agent.py). Bytes travel as base64 and a RemotePath as its text,
so ops can take and return them.
"""

import base64
import json
from collections.abc import Callable
from typing import Any

BYTES_TAG = "$bytes"
PATH_TAG = "$path"


def encode(message: dict[str, Any], path_type: type | None = None) -> str:
    """`message` as one line. `path_type` instances are sent as paths.

    Raises:
        TypeError: a value JSON can't carry.
    """

    def default(value: Any) -> dict[str, str]:
        if isinstance(value, bytes):
            return {BYTES_TAG: base64.b64encode(value).decode("ascii")}
        if path_type is not None and isinstance(value, path_type):
            return {PATH_TAG: str(value)}
        raise TypeError(f"can't send a {type(value).__name__}")

    return json.dumps(message, default=default) + "\n"


def decode(line: str, as_path: Callable[[str], Any] = str) -> dict[str, Any]:
    """The message in one line; `as_path` turns a sent path back into an object.

    Raises:
        ValueError: not a JSON line.
    """

    def hook(value: dict[str, Any]) -> Any:
        if value.keys() == {BYTES_TAG}:
            return base64.b64decode(value[BYTES_TAG])
        if value.keys() == {PATH_TAG}:
            return as_path(value[PATH_TAG])
        return value

    return json.loads(line, object_hook=hook)
