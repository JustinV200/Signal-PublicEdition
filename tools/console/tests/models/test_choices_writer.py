"""model-settings.json: only checked values go in, other keys stay, a bad file is set aside."""

import json
from datetime import datetime
from pathlib import Path

import pytest

from signal_console.models import ChoiceError, ChoiceRefused, settings_block, write_choice

SAMPLE = Path(__file__).parents[3] / "sessions" / "tests" / "data" / "model-settings-sample.json"


def _clock() -> datetime:
    return datetime(2027, 1, 25, 12, 0)


def _write(path: Path, field: str, value: object) -> None:
    write_choice(path, field, value, lock=path.parent / "models.lock", clock=_clock)


def _read(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_written_file_matches_the_sample(tmp_path: Path) -> None:
    path = tmp_path / "model-settings.json"
    for field, value in [
        ("style", "saver"),
        ("source.local", True),
        ("source.claude", True),
        ("usage_cap", 50),
        ("role.orchestration", "opus"),
        ("role.planning", "fable"),
        ("role.building", "local/example-27b"),
        ("role.reviewing", "sonnet"),
        ("role.design", "haiku"),
        ("trial.building", "local/example-27b"),
        ("local_url", "http://127.0.0.1:1234"),
    ]:
        _write(path, field, value)

    # The sessions tool's reader is tested on this same file.
    assert _read(path) == _read(SAMPLE)


def test_codex_can_be_switched(tmp_path: Path) -> None:
    path = tmp_path / "model-settings.json"
    _write(path, "source.codex", True)
    assert _read(path)["sources"]["codex"] is True


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("source.other", True),
        ("abliterated", {}),
        ("style", "fastest"),
        ("source.local", "yes"),
        ("usage_cap", 0),
        ("usage_cap", 101),
        ("usage_cap", True),
        ("role.building", "codex/x"),
        ("role.building", "local/a\nb"),
        ("trial.building", "opus"),
    ],
)
def test_unknown_field_or_value_refused(tmp_path: Path, field: str, value: object) -> None:
    path = tmp_path / "model-settings.json"
    with pytest.raises(ChoiceError):
        _write(path, field, value)
    assert not path.exists()


@pytest.mark.parametrize(
    "url",
    [
        "http://192.168.1.20:1234",
        "http://127.0.0.1.evil.com:80",
        "https://127.0.0.1:1234",
        "http://user@127.0.0.1:1234",
        "http://127.0.0.1:99999",
        "http://127.0.0.1:1234/other",
    ],
)
def test_address_off_this_pc_refused(tmp_path: Path, url: str) -> None:
    with pytest.raises(ChoiceError):
        _write(tmp_path / "s.json", "local_url", url)


def test_address_without_a_port_refused(tmp_path: Path) -> None:
    with pytest.raises(ChoiceError):
        _write(tmp_path / "s.json", "local_url", "http://127.0.0.1")


def test_other_keys_kept(tmp_path: Path) -> None:
    path = tmp_path / "model-settings.json"
    kept = {
        "version": 1,
        "mine": 1,
        "sources": {"claude": True, "codex": True},
        "abliterated": {"x": 2},
    }
    path.write_text(json.dumps(kept), encoding="utf-8")

    _write(path, "style", "best")

    data = _read(path)
    assert (data["mine"], data["abliterated"], data["sources"]["codex"]) == (1, {"x": 2}, True)


def test_last_source_cannot_be_turned_off(tmp_path: Path) -> None:
    path = tmp_path / "model-settings.json"
    with pytest.raises(ChoiceRefused):
        _write(path, "source.claude", False)

    _write(path, "source.local", True)
    _write(path, "source.claude", False)
    with pytest.raises(ChoiceRefused):
        _write(path, "source.local", False)


def test_unreadable_file_kept_aside(tmp_path: Path) -> None:
    path = tmp_path / "model-settings.json"
    path.write_bytes(b'{"version": 1, "style": "sav')
    assert settings_block(path)["is_unreadable"]

    _write(path, "style", "saver")

    aside = tmp_path / "model-settings.unreadable-2027-01-25-120000.json"
    assert aside.read_bytes() == b'{"version": 1, "style": "sav'
    settings = settings_block(path)
    assert (settings["style"], settings["is_unreadable"]) == ("saver", False)


def test_allow_switches_add_and_remove_one_job(tmp_path: Path) -> None:
    path = tmp_path / "model-settings.json"
    _write(path, "allow.building", True)
    _write(path, "allow.reviewing", True)
    _write(path, "allow.building", False)
    _write(path, "allow.rooms", True)

    assert _read(path)["abliterated"] == {"write_roles": ["reviewing"], "rooms": True}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("allow.design", True),
        ("allow.building", "yes"),
        ("variant", {"normal": "local/a"}),
        ("variant", {"normal": "opus", "use": None}),
    ],
)
def test_bad_abliterated_values_refused(tmp_path: Path, field: str, value: object) -> None:
    with pytest.raises(ChoiceError):
        _write(tmp_path / "model-settings.json", field, value)


def test_a_version_is_chosen_only_with_a_pin_naming_the_pair(tmp_path: Path) -> None:
    path = tmp_path / "model-settings.json"
    choice = {"normal": "local/a", "use": "local/a-heretic"}
    with pytest.raises(ChoiceRefused):
        _write(path, "variant", choice)
    pins = {"local/a-heretic": {"normal": "local/a"}}
    path.write_text(json.dumps({"version": 1, "abliterated": {"pins": pins}}), encoding="utf-8")

    _write(path, "variant", choice)
    assert _read(path)["abliterated"]["variant"] == {"local/a": "local/a-heretic"}
    _write(path, "variant", choice | {"use": None})
    assert _read(path)["abliterated"]["variant"] == {}


@pytest.mark.parametrize("table", [[], {"marked": "local/x"}])
def test_lost_marks_show_local_off_as_the_daemon_has_it(tmp_path: Path, table: object) -> None:
    path = tmp_path / "model-settings.json"
    content = {"version": 1, "sources": {"local": True}, "abliterated": table}
    path.write_text(json.dumps(content), encoding="utf-8")

    assert settings_block(path)["sources"]["local"] is False


@pytest.mark.parametrize("role", ["main", "manager"])
def test_main_and_managers_have_their_own_switch(tmp_path: Path, role: str) -> None:
    path = tmp_path / "model-settings.json"
    _write(path, f"allow.{role}", True)
    assert _read(path)["abliterated"] == {"write_roles": [role]}

    _write(path, f"allow.{role}", False)
    assert _read(path)["abliterated"] == {"write_roles": []}


@pytest.mark.parametrize("name", ["planning", "design", "builder", "helper", "room_agent"])
def test_a_role_with_no_switch_is_refused(tmp_path: Path, name: str) -> None:
    path = tmp_path / "model-settings.json"
    with pytest.raises(ChoiceError):
        _write(path, f"allow.{name}", True)
    assert not path.exists()
