"""Room names become safe folder names; clashes get a number."""

import pytest

from signal_rooms.store import folder_name, unique_folder


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Team A", "Team A"),
        (r"a/b\c", "a_b_c"),
        ("bad:name?", "bad_name_"),
        ("  dots... ", "dots"),
        ("...", "Room"),
        ("CON", "CON_"),
        ("con.txt", "con_.txt"),
        ("LPT9", "LPT9_"),
        ("COM¹", "COM¹_"),
        ("CONIN$", "CONIN$_"),
        ("conout$.txt", "conout$_.txt"),
        ("a\ud800b", "ab"),  # a lone surrogate (category Cs) can't be encoded in a path
        ("x​y", "xy"),
        ("n" * 80, "n" * 64),
    ],
)
def test_folder_name_table(name, expected):
    assert folder_name(name) == expected


def test_unique_folder_adds_a_number_on_clash(tmp_path):
    (tmp_path / "team").mkdir()
    chosen = unique_folder(tmp_path, "Team", taken={"Team (2)"})
    assert chosen == tmp_path / "Team (3)"
    assert not chosen.exists()
