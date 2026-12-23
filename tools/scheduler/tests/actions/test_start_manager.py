"""start_manager through the daemon: a started manager's run carries its link, and a refusal
by the sessions daemon's usage guard is logged as skipped."""

from datetime import datetime, timedelta

import pytest

from signal_scheduler.actions import action_runners
from signal_scheduler.client import DaemonError
from signal_scheduler.config import Settings
from signal_scheduler.daemon import Daemon, DaemonDeps
from signal_scheduler.history import read_runs
from signal_scheduler.store import ItemStore, queue_run

START = datetime(2026, 12, 15, 12, 0).astimezone()
ITEM = {
    "name": "Nightly tidy",
    # Not due today: only the queued Run now fires.
    "trigger": {"kind": "time", "schedule": "once", "at": "2026-12-20T08:00"},
    "action": {"kind": "start_manager", "prompt": "tidy the repo", "repo": "C:/src/Signal"},
    "owner": "owner",
}
REFUSAL = "Usage guard: 5-hour usage is 95% (limit 90%). A new manager was not created."


class FakeSessions:
    """Answers create_manager with a new manager, or refuses as the usage guard does."""

    def __init__(self, refusal: str | None) -> None:
        self.refusal = refusal
        self.calls: list[tuple[str, dict]] = []

    def call(self, op: str, args: dict | None = None) -> dict:
        self.calls.append((op, args or {}))
        if self.refusal:
            raise DaemonError(self.refusal)
        return {"id": "mgr-9", "name": args["name"]}


@pytest.mark.parametrize(
    ("refusal", "result", "link"),
    [
        (None, "ran", {"kind": "agent", "id": "mgr-9", "name": "Nightly tidy"}),
        (REFUSAL, "skipped", None),
    ],
    ids=["started", "usage-guard-refused"],
)
def test_start_manager_run_is_logged(tmp_path, tools, refusal, result, link) -> None:
    item = ItemStore(tmp_path).add(ITEM, "page", START - timedelta(days=1))
    queue_run(tmp_path, {"item_id": item["id"]}, "page", START)
    sessions = FakeSessions(refusal)
    deps = DaemonDeps(tmp_path, Settings(), sessions, tools, action_runners())

    Daemon(deps).tick(START + timedelta(seconds=1))

    [(op, args)] = sessions.calls
    assert op == "create_manager" and "force" not in args
    assert args["prompt"].startswith("[Signal schedule]")
    [run] = read_runs(tmp_path)
    assert (run["result"], run.get("link")) == (result, link)
    if refusal:
        assert "usage guard" in run["reason"] and "95%" in run["reason"]


@pytest.mark.parametrize(
    ("item_model", "config_model", "ceiling", "sent", "words"),
    [
        ("opus", "default", None, "opus", None),
        (None, "sonnet", None, "sonnet", None),
        # "default" sends nothing: the sessions daemon resolves and caps its own default.
        (None, "default", "sonnet", None, None),
        ("fable", "default", "opus", "opus", "asked for fable, capped at opus"),
    ],
)
def test_start_manager_sends_the_capped_model(
    tmp_path, tools, model_files, item_model, config_model, ceiling, sent, words
) -> None:
    config_file, ceiling_file = model_files
    config_file.write_text(f'[agents]\nmodel = "{config_model}"\n', encoding="utf-8")
    if ceiling:
        ceiling_file.write_text(f'{{"version": 1, "highest": "{ceiling}"}}', encoding="utf-8")
    action = {**ITEM["action"], **({"model": item_model} if item_model else {})}
    item = ItemStore(tmp_path).add({**ITEM, "action": action}, "page", START - timedelta(days=1))
    queue_run(tmp_path, {"item_id": item["id"]}, "page", START)
    sessions = FakeSessions(None)

    Daemon(DaemonDeps(tmp_path, Settings(), sessions, tools, action_runners())).tick(
        START + timedelta(seconds=1)
    )

    [(_, args)] = sessions.calls
    assert args.get("model") == sent
    [run] = read_runs(tmp_path)
    assert words is None or words in run["reason"]
