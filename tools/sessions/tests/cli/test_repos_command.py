"""`sessions repos --json`: the repo list as `[{name, path}]`, filtered like the text form."""

import argparse
import json
from pathlib import Path
from types import SimpleNamespace

from claude_sessions.cli.local_commands import run_repos


def test_repos_json_lists_name_and_path_and_applies_the_query(tmp_path: Path, capsys) -> None:
    for name in ("zz-b14c-one", "zz-b14c-two"):
        (tmp_path / name / ".git").mkdir(parents=True)
    settings = SimpleNamespace(repo_roots=[tmp_path], max_depth=2)

    run_repos(argparse.Namespace(query="ONE", json=True), settings)  # type: ignore[arg-type]

    assert json.loads(capsys.readouterr().out) == [
        {"name": "zz-b14c-one", "path": str(tmp_path / "zz-b14c-one")}
    ]
