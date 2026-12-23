"""Profile names: the control/bidi block-list, the length bounds, and the save/load round trip."""

import pytest

from signal_rooms.identity import Profile, ProfileError, load_profile, save_profile, validate_name


@pytest.mark.parametrize(
    ("text", "expected"), [("Sam", "Sam"), (" Ann ", "Ann"), ("x" * 64, "x" * 64)]
)
def test_good_names(text, expected):
    assert validate_name(text, "name") == expected


@pytest.mark.parametrize("text", ["", "   ", "x" * 65, "a\nb", "a‮b", 5])
def test_bad_names(text):
    with pytest.raises(ProfileError):
        validate_name(text, "name")


def test_save_load_round_trip(tmp_path):
    avatar = tmp_path / "me.png"
    avatar.write_bytes(b"png")
    save_profile(tmp_path, Profile("Ann", "DESK", str(avatar)))
    assert load_profile(tmp_path) == Profile("Ann", "DESK", str(avatar))
    with pytest.raises(ProfileError):
        save_profile(tmp_path, Profile("Ann", "DESK", str(tmp_path / "missing.png")))
