"""assignment_check.cli: a bad config is said out loud, and the sign-in test takes the lock."""

import pytest

from mail_digest.assignment_check import cli, live
from mail_digest.memory import run_lock


@pytest.mark.parametrize(
    ("text", "sentence"),
    [(None, cli.BAD_CONFIG), ("[moodle]\ncourses = []\n", cli.NO_COURSES)],
    ids=["missing", "no-courses"],
)
def test_an_unusable_config_is_spoken_and_starts_no_check(tmp_path, monkeypatch, text, sentence):
    spoken = []
    path = tmp_path / "assignment-check.toml"
    if text:
        path.write_text(text, encoding="utf-8")
    monkeypatch.setattr(live, "CHECK_CONFIG_PATH", path)
    monkeypatch.setattr(cli, "LOCK_PATH", tmp_path / "run.lock")
    monkeypatch.setattr(cli, "CHECK_LOG_PATH", tmp_path / "check.log")
    monkeypatch.setattr(cli, "setup_logging", lambda path: None)
    monkeypatch.setattr(cli, "send_notify", lambda text, source: spoken.append(text))
    monkeypatch.setattr(cli, "run_check", lambda deps: (_ for _ in ()).throw(AssertionError))
    assert cli.main([]) == 1
    assert spoken == [sentence]


def test_the_sign_in_test_waits_for_a_running_check(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(cli, "LOCK_PATH", tmp_path / "run.lock")
    monkeypatch.setattr(cli, "load_checker_config", lambda path: None)
    monkeypatch.setattr(cli, "sign_in_test", lambda config: (_ for _ in ()).throw(AssertionError))
    with run_lock(tmp_path / "run.lock"):
        assert cli.main(["--sign-in-test"]) == 1
    assert cli.LOCK_HELD in capsys.readouterr().out
