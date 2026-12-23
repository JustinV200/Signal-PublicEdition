"""file_version fields: builders and the parser agree, and bad fields are refused whole."""

import pytest
from fakes.content_room import ContentRoom

from signal_rooms.files import FileVersionError, parse_version, tombstone_fields, version_fields

SHA = "ab" * 32
BASE = "cd" * 32


def _record(room, fields, item_type="file_version"):
    return room.item(room.owner, 1, None, item_type, **fields)


def test_round_trip():
    room = ContentRoom()
    fields = version_fields("Sub/A.txt", (SHA, 5, False), [BASE])
    version = parse_version(_record(room, fields), fields)
    assert (version.path, version.key, version.sha256, version.base, version.by) == (
        "Sub/A.txt", "sub/a.txt", SHA, (BASE,), "member",
    )  # fmt: skip
    tomb = tombstone_fields("a.txt", [BASE])
    assert parse_version(_record(room, tomb), tomb).deleted


def _good(**changes):
    return {**version_fields("a.txt", (SHA, 5, False), []), **changes}


@pytest.mark.parametrize(
    ("fields", "item_type"),
    [
        (_good(path="../x"), "file_version"),
        (_good(sha256="zz" * 32), "file_version"),
        (_good(sha256=None, size=5), "file_version"),
        (_good(sha256=None, size=0, exec=True), "file_version"),
        (_good(by="agent"), "file_version"),
        (_good(agent="bot"), "file_version"),
        (_good(extra=1), "file_version"),
        (_good(base=[f"{i:064x}" for i in range(9)]), "file_version"),
        (_good(base=[BASE, BASE]), "file_version"),
        (_good(path="é.txt"), "file_version"),
        (_good(), "chat"),  # a record of another type
    ],
)
def test_refused_fields(fields, item_type):
    room = ContentRoom()
    with pytest.raises(FileVersionError):
        parse_version(_record(room, fields, item_type), fields)
