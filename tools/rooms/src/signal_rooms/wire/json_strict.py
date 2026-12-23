"""Strict JSON loading for frames.

No frame or record carries floats, and duplicate keys would let two parsers see two
values, so both are refused. Input is bytes and decoded as UTF-8 only: handing bytes
to json.loads would let it sniff UTF-16/32.
"""

import json
from typing import Any


class JsonError(ValueError):
    """The bytes aren't strict JSON; the message says why."""


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise JsonError(f"duplicate key {key!r}")
        result[key] = value
    return result


def _refuse(token: str) -> Any:
    raise JsonError(f"numbers like {token} aren't allowed (whole numbers only)")


def loads_strict(raw: bytes) -> Any:
    """Decode UTF-8 JSON bytes with no floats, NaN/Infinity or duplicate keys.

    Raises:
        JsonError: bad UTF-8, bad JSON, a float, a duplicate key, a lone surrogate,
            too many digits or nesting too deep.
    """
    try:
        text = raw.decode("utf-8")
        value = json.loads(
            text,
            object_pairs_hook=_no_duplicate_keys,
            parse_float=_refuse,
            parse_constant=_refuse,
        )
        # A \ud800-style escape decodes to a str that isn't valid UTF-8; refuse it here.
        json.dumps(value, ensure_ascii=False).encode("utf-8")
        return value
    except JsonError:
        raise
    except UnicodeEncodeError as error:
        raise JsonError("text has a lone surrogate") from error
    except RecursionError as error:
        raise JsonError("nested too deeply") from error
    except ValueError as error:  # includes UnicodeDecodeError and the int digit limit
        raise JsonError(f"not valid JSON: {error}") from error
