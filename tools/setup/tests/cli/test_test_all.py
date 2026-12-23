"""`setup test-all`: pass, fail and skipped rows from a fake runner, and the exit code."""

from pathlib import Path

from signal_setup.cli import test_all


def _project(root: Path, folder: str) -> None:
    (root / folder / "tests").mkdir(parents=True)
    (root / folder / "pyproject.toml").write_text("[project]\n")
    (root / folder / "tests" / "test_x.py").write_text("")


def test_table_has_pass_fail_and_skipped_rows(tmp_path, capsys):
    for folder in ("tools/mail", "tools/brief", "tools/usage", "packages/jsonstate"):
        _project(tmp_path, folder)
    # A project whose tests/ holds only a stale .pyc has nothing to run.
    stale = tmp_path / "packages/stale/tests/__pycache__"
    stale.mkdir(parents=True)
    (stale / "test_x.cpython-312.pyc").write_bytes(b"")
    (tmp_path / "packages/stale/pyproject.toml").write_text("[project]\n")
    calls = []

    def fake_runner(argv, cwd, env):
        calls.append((cwd.relative_to(tmp_path).as_posix(), env))
        return (1, "boom\nFAILED x") if cwd.name == "brief" else (0, "ok")

    code = test_all.run_all(
        tmp_path, fake_runner, scratch=Path("scratch"), set_up_ids={"mail", "brief"}
    )

    out = capsys.readouterr().out
    assert code == 1
    assert [c[0] for c in calls] == ["tools/brief", "tools/mail", "packages/jsonstate"]
    assert "UV_PROJECT_ENVIRONMENT" in calls[2][1]  # --scratch gives each suite its own venv
    assert "usage" in out and "not set up" in out and "FAILED x" in out
    assert "2 passed, 1 failed, 1 skipped" in out
