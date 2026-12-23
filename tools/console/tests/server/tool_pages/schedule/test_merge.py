"""Merging the four sources into rows: states, joins, error rows and the sort order."""

import pytest

from signal_console.server.tool_pages.schedule._rows import Sources, merge_rows
from signal_console.server.tool_pages.schedule._sources import SourceError

NEXT = "2026-12-16T08:00:00-05:00"
OWNER = {"owner": "owner", "created_by": "page", "paused": False}


def item(item_id="s-00000001", **extra):
    return {
        "id": item_id,
        "name": "",
        "trigger": {"kind": "time"},
        "action": {"kind": "prompt_main"},
        "trigger_words": "Every day at 8:00 AM",
        "checked": None,
        "next_run": NEXT,
        "last_run": None,
        "ended": None,
        **OWNER,
        **extra,
    }


EVENT = {
    "trigger": {"kind": "tool_down"},
    "next_run": None,
    "checked": {"method": "poll", "minutes": 10},
}
AGENT = {"owner": "agent:m-1", "trigger_words": "In 30 minutes"}
WAIT = {
    "id": "w-0a1b2c3d",
    "agent": "m-1",
    "what": "PR #42 merges",
    "since": "2026-12-15T13:40:00",
    "item_id": "s-00000001",
}
SETUP = {"tool": "rcs", "task": "Signal rcs", "trigger": "logon", "state": "on", "running": True}


def merge(items=(), waits=(), contracts=None, setup=(), approval="approved", platform="windows"):
    sources = Sources(
        items=list(items) if not isinstance(items, SourceError) else items,
        waits=list(waits) if not isinstance(waits, SourceError) else waits,
        contracts=contracts or {},
        setup=list(setup) if not isinstance(setup, SourceError) else setup,
        approval_state=approval,
        tool_names={"trading-desk": "Trading desk"},
        platform=platform,
    )
    return merge_rows(sources)


# (case, merge kwargs, expected {field: value} on the first row)
CASES = [
    (
        "daily",
        {"items": [item(name="Brief")]},
        {
            "key": "scheduler:s-00000001",
            "source": "scheduler",
            "state": "scheduled",
            "name": "Brief",
        },
    ),
    (
        "paused",
        {"items": [item(paused=True, next_run=None)]},
        {"state": "paused", "next_run": None},
    ),
    (
        "ended",
        {"items": [item(ended="its time has passed", next_run=None)]},
        {"state": "ended", "ended_words": "its time has passed"},
    ),
    (
        "blocked",
        {"items": [item(action={"kind": "tool_command"})], "approval": "not_approved"},
        {"state": "blocked"},
    ),
    (
        "approved command",
        {"items": [item(action={"kind": "tool_command"})]},
        {"state": "scheduled"},
    ),
    (
        "event",
        {"items": [item(**EVENT)]},
        {"state": "watching", "checked_words": "Checked every 10 minutes"},
    ),
    (
        "wait joined to its agent item",
        {"items": [item(**AGENT)], "waits": [WAIT]},
        {
            "key": "wait:w-0a1b2c3d",
            "source": "agent",
            "name": "Waiting for: PR #42 merges",
            "since": "2026-12-15T13:40:00",
            "item_id": "s-00000001",
            "can_pause": False,
        },
    ),
    (
        "wait whose item is gone",
        {"waits": [WAIT]},
        {"state": "ended", "ended_words": "its schedule is gone"},
    ),
    (
        "agent item with no wait",
        {"items": [item(**AGENT)]},
        {"key": "scheduler:s-00000001", "source": "agent", "name": "Waiting for: In 30 minutes"},
    ),
    (
        "contract with a next run",
        {"contracts": {"trading-desk": [{"id": "eod", "name": "End of day", "next_run": NEXT}]}},
        {"key": "tool:trading-desk:eod", "state": "scheduled", "trigger_words": "its own timer"},
    ),
    (
        "contract with bad words and next run",
        {
            "contracts": {
                "trading-desk": [{"id": "eod", "name": "", "words": {}, "next_run": 5}],
            }
        },
        {"state": "not_running", "trigger_words": "its own timer", "next_run": None},
    ),
    (
        "contract with none",
        {"contracts": {"trading-desk": [{"id": "eod", "name": "x"}]}},
        {"state": "not_running"},
    ),
    (
        "contract paused",
        {
            "contracts": {
                "trading-desk": [{"id": "eod", "name": "x", "paused": True, "next_run": NEXT}]
            }
        },
        {"state": "paused", "next_run": None},
    ),
    (
        "contract last run with no result",
        {
            "contracts": {
                "trading-desk": [
                    {
                        "id": "w",
                        "name": "x",
                        "last_run": NEXT,
                        "last_result": None,
                        "last_detail": "woke by input",
                    }
                ]
            }
        },
        {"last_run": {"at": NEXT, "result": None, "reason": "woke by input", "link": None}},
    ),
    (
        "logon task running",
        {"setup": [SETUP]},
        {"state": "on", "is_logon": True, "key": "setup:rcs"},
    ),
    ("logon task not running", {"setup": [{**SETUP, "running": False}]}, {"state": "not_running"}),
    (
        "daily task",
        {"setup": [{**SETUP, "trigger": "daily", "state": "on", "next_run": NEXT}]},
        {"state": "scheduled", "trigger_words": "Daily (Task Scheduler)", "next_run": NEXT},
    ),
    ("task off", {"setup": [{**SETUP, "trigger": "daily", "state": "off"}]}, {"state": "paused"}),
    ("task missing", {"setup": [{**SETUP, "state": "missing"}]}, {"state": "missing"}),
    (
        "a setup task is hidden while its tool lists its own rows",
        {
            "setup": [{**SETUP, "tool": "jobhunt", "trigger": "daily", "state": "on"}],
            "contracts": {"jobhunt": [{"id": "at-0900", "name": "Zzz job runs"}]},
        },
        {"key": "tool:jobhunt:at-0900"},
    ),
    (
        "a missing setup task stays beside the tool's rows",
        {
            "setup": [{**SETUP, "tool": "jobhunt", "trigger": "daily", "state": "missing"}],
            "contracts": {"jobhunt": [{"id": "at-0900", "name": "Zzz job runs"}]},
        },
        {"key": "setup:jobhunt", "state": "missing"},
    ),
    (
        "linux timer",
        {"setup": [{**SETUP, "trigger": "daily", "next_run": NEXT}], "platform": "linux"},
        {"trigger_words": "systemd timer"},
    ),
    (
        "a tool that failed",
        {"contracts": {"trading-desk": SourceError("Trading desk couldn't be read: down")}},
        {
            "kind": "error",
            "key": "error:trading-desk",
            "error": "Trading desk couldn't be read: down",
        },
    ),
]


@pytest.mark.parametrize(("kwargs", "expected"), [c[1:] for c in CASES], ids=[c[0] for c in CASES])
def test_merge_rows(kwargs, expected):
    row = merge(**kwargs)[0]

    assert {key: row[key] for key in expected} == expected


def test_merge_sorts_by_next_run_then_watching_then_the_rest_then_logon():
    rows = merge(
        items=[
            item("s-00000001", name="B", next_run="2026-12-17T08:00:00-05:00"),
            item("s-00000002", name="A", next_run=NEXT),
            item("s-00000003", name="Alpha watch", **EVENT),
            item("s-00000004", name="Off", paused=True, next_run=None),
        ],
        contracts={"trading-desk": SourceError("Trading desk couldn't be read: down")},
        setup=[SETUP],
    )

    assert [row["key"] for row in rows] == [
        "scheduler:s-00000002",
        "scheduler:s-00000001",
        "scheduler:s-00000003",
        "error:trading-desk",
        "scheduler:s-00000004",
        "setup:rcs",
    ]


def test_a_logon_setup_task_stays_beside_its_tools_own_rows():
    rows = merge(
        setup=[{**SETUP, "tool": "trading-desk", "state": "on"}],
        contracts={"trading-desk": [{"id": "eod", "name": "End of day"}]},
    )

    assert [row["key"] for row in rows] == ["tool:trading-desk:eod", "setup:trading-desk"]


@pytest.mark.parametrize(
    ("kwargs", "words"),
    [
        ({"setup": [{**SETUP, "trigger": "daily", "outside": "runs at 07:30"}]}, "runs at 07:30"),
        (
            {"contracts": {"trading-desk": [{"id": "eod", "changed_outside": "task differs"}]}},
            "task differs",
        ),
        ({"setup": [{**SETUP, "outside": "x" * 1000}]}, "x" * 300),
        ({"setup": [{**SETUP, "outside": 5}]}, None),
        ({"setup": [SETUP]}, None),
    ],
)
def test_changed_outside_passes_through(kwargs, words):
    assert merge(**kwargs)[0]["changed_outside"] == words
