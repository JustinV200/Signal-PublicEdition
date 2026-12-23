"""Saving a chain through the CLI: following an unknown schedule or closing a loop
(A then B then A, or an item following itself) is refused with the loop in words."""

import io
import json
from datetime import datetime

import pytest

from signal_scheduler.cli import CliEnv, main
from signal_scheduler.config import Settings
from signal_scheduler.store import TOKEN_ENV, ItemStore, write_new_token

NOW = datetime(2026, 12, 15, 12, 0).astimezone()
NOTIFY = {"kind": "notify", "channels": ["brief"], "text": "next"}
LATER = {"kind": "time", "schedule": "once", "at": "2026-12-20T08:00"}


def _cli(state_dir, argv: list[str], item: dict) -> tuple[int, dict]:
    out = io.StringIO()
    env = CliEnv(
        state_dir=state_dir,
        environ={TOKEN_ENV: (state_dir / "token").read_text(encoding="utf-8").strip()},
        stdin=io.StringIO(json.dumps(item)),
        stdout=out,
        now=NOW,
        settings=Settings(),
    )
    return main([*argv, "--creator", "page", "--json"], env), json.loads(out.getvalue())


def _follows(item_id: str) -> dict:
    return {"kind": "item_done", "item": item_id}


@pytest.mark.parametrize(
    ("change", "words"),
    [
        ("a-follows-b", "This chain would loop back to itself (Brief → Digest → Brief)."),
        ("a-follows-a", "This chain would loop back to itself (Brief → Brief)."),
        ("a-follows-unknown", "The schedule it follows isn't saved any more. Pick another one."),
        ("a-follows-nothing", "Pick the schedule to follow."),
    ],
    ids=["a-follows-b", "a-follows-a", "a-follows-unknown", "a-follows-nothing"],
)
def test_a_chain_that_loops_or_follows_nothing_is_refused(tmp_path, change, words) -> None:
    write_new_token(tmp_path)
    item = {"action": NOTIFY, "owner": "owner"}
    _, out = _cli(tmp_path, ["add"], {**item, "name": "Brief", "trigger": LATER})
    first = out["item"]
    code, out = _cli(
        tmp_path, ["add"], {**item, "name": "Digest", "trigger": _follows(first["id"])}
    )
    assert code == 0  # B following A is a chain, not a loop
    second = out["item"]
    targets = {"a-follows-b": second["id"], "a-follows-a": first["id"], "a-follows-nothing": ""}
    target = targets.get(change, "s-00000000")

    code, out = _cli(tmp_path, ["edit", first["id"]], {"trigger": _follows(target)})

    assert code == 1
    assert out["errors"] == {"trigger.item": words}
    assert ItemStore(tmp_path).get(first["id"])["trigger"] == LATER
