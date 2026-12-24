"""load_setups: the owner's file as the console writes it, and every way it can be damaged.

One wrong value makes the whole file unreadable, by the same rules as the console's reader.
"""

import json
from pathlib import Path

import pytest
from support.named import SETUP_ID, setup_entry, write_setups

from claude_sessions.named import SetupsUnreadable, find_by_id, find_by_name, load_setups


def test_a_good_file_and_a_missing_one(setups_file: Path) -> None:
    assert load_setups() == () and find_by_name("Desk") is None
    # A model this version doesn't know is for opening to refuse, not a damaged file.
    other = setup_entry("Büro", "11111111", model="codex/gone model?", instructions="é\n{x}\t")
    write_setups(setups_file, setup_entry(), other)

    assert [setup.id for setup in load_setups()] == [SETUP_ID, "11111111"]
    assert find_by_name("  bÜRO ") == find_by_id("11111111")
    assert find_by_id("11111111").instructions == "é\n{x}\t"


GOOD = {"version": 1, "managers": [setup_entry()]}
BAD_VALUES = {
    "id": [None, 5, "", "0A1B2C3D", "0a1b2c3", "0a1b2c3d\n", "../../x"],
    "name": [None, 5, "", "  ", " Desk", "a\nb", "a\u202eb", "x" * 61],
    "model": [5, ["opus"], False],
    "repo": [5, "", " ", "C:/a\nb", "x" * 1001],
    "instructions": [None, 5, "x" * 8001, "a\x00b", "\ud800"],
}
DAMAGED = [
    b"", b"{", b"\xff\xfe", b"[]", b"null", b"[" * 200_000,
    json.dumps({**GOOD, "version": 2}).encode(), json.dumps({**GOOD, "version": True}).encode(),
    json.dumps({**GOOD, "more": 1}).encode(), json.dumps({"version": 1}).encode(),
    json.dumps({**GOOD, "managers": {}}).encode(), json.dumps({**GOOD, "managers": [5]}).encode(),
]  # fmt: skip


@pytest.mark.parametrize("content", DAMAGED, ids=range(len(DAMAGED)))
def test_a_damaged_file_is_unreadable(setups_file: Path, content: bytes) -> None:
    setups_file.write_bytes(content)
    with pytest.raises(SetupsUnreadable):
        load_setups()


@pytest.mark.parametrize(
    ("key", "value"), [(key, value) for key, values in BAD_VALUES.items() for value in values]
)
def test_one_bad_value_makes_the_whole_file_unreadable(setups_file, key, value) -> None:
    write_setups(setups_file, setup_entry("Good", "11111111"), {**setup_entry(), key: value})
    with pytest.raises(SetupsUnreadable):
        load_setups()


def test_shared_ids_or_names_missing_or_unknown_keys_and_too_many(setups_file: Path) -> None:
    short = setup_entry()
    del short["repo"]
    many = [setup_entry(f"M{index}", f"{index:08x}") for index in range(21)]
    for entries in (
        [setup_entry("One"), setup_entry("Two")],
        [setup_entry("Desk"), setup_entry("DESK", "11111111")],
        [short],
        [{**setup_entry(), "color": "red"}],
        many,
    ):
        write_setups(setups_file, *entries)
        with pytest.raises(SetupsUnreadable):
            load_setups()
    write_setups(setups_file, *many[:20])
    assert len(load_setups()) == 20


def test_a_file_that_cant_be_opened_is_unreadable_not_missing(setups_file: Path) -> None:
    setups_file.mkdir()
    with pytest.raises(SetupsUnreadable):
        load_setups()
