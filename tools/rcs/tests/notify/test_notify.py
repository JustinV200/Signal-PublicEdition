"""Tests for rcs notify: delivery rules, merge and caps, job ids, refusals, and two writers."""

import dataclasses
import json
import logging
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from signal_brief import current_entries, local_now
from signal_jsonstate import StateFileError
from support.fakes import (
    FAKE_GMCLI,
    FakeGmcli,
    fake_config,
    make_brief_paths,
    make_paths,
    set_owner_channel,
)

from rcs_tool.config import NotifySettings
from rcs_tool.engine import Engine
from rcs_tool.notify import (
    HELD_CAP,
    HELD_QUIET,
    NOT_SENT,
    SENT,
    Notifier,
    NotifyRefused,
    NotifyRequest,
)
from rcs_tool.notify import notifier as notifier_module
from rcs_tool.owner import AGENT_MARKER, OwnerReplier, is_live_job, mint_job

NOW = local_now()
CHANNEL = "40"
ECHO = {"stdout": {"conversation_id": CHANNEL, "message_id": "m-echo", "sent": True, "tmp_id": "t"}}
RUN_CLI = Path(__file__).parents[1] / "support" / "run_cli.py"
DEFAULTS = NotifySettings()
LIVE_JOB = "live"  # a step's job id placeholder: replaced with a freshly minted id


def _setup(monkeypatch, tmp_path, *, asleep=False, notify=DEFAULTS):
    gmcli = FakeGmcli(monkeypatch, tmp_path, {"send text": ECHO})
    paths, brief_paths = make_paths(tmp_path), make_brief_paths(tmp_path)
    set_owner_channel(paths, CHANNEL)
    brief_paths.sleep_state.write_text(json.dumps({"is_asleep": asleep}), encoding="utf-8")
    config = dataclasses.replace(fake_config(), notify=notify)
    notifier = Notifier(Engine(config.engine, paths), paths, brief_paths, config)
    return notifier, gmcli, paths, brief_paths, config


def _sent(gmcli: FakeGmcli) -> list[str]:
    prefix = f"--message={AGENT_MARKER} "
    args = [arg for argv in gmcli.calls() for arg in argv]
    return [arg.removeprefix(prefix) for arg in args if arg.startswith(prefix)]


def _briefed(brief_paths) -> list[str]:
    return [entry.content.title for entry in current_entries(brief_paths)]


def _run(notifier, paths, config, steps) -> None:
    """Each step is (seconds after NOW, "flush") or (seconds, NotifyRequest)."""
    for offset_s, step in steps:
        now = NOW + timedelta(seconds=offset_s)
        if step == "flush":
            notifier.flush(now)
            continue
        if step.job_id == LIVE_JOB:
            step = dataclasses.replace(step, job_id=mint_job(paths, config.owner, now))
        notifier.notify(step, now)


def _req(text, priority="normal", reply=False, job_id=""):
    return NotifyRequest(text, priority, "session", reply, job_id)


@pytest.mark.parametrize(
    ("asleep", "notify", "steps", "expected_sent", "expected_brief"),
    [
        pytest.param(  # quiet hours: only urgent and a live reply go out
            True,
            NotifySettings(),
            [
                (0, _req("a")),
                (1, _req("b", priority="urgent")),
                (2, _req("c", reply=True, job_id=LIVE_JOB)),
                (61, "flush"),
            ],
            ["b", "c"],
            ["a"],
            id="quiet-hours",
        ),
        pytest.param(  # the buffer waits out its window, then goes as one text
            False,
            NotifySettings(),
            [(0, _req("a")), (10, _req("b")), (30, "flush"), (61, "flush"), (62, "flush")],
            ["2 updates:\n- a\n- b"],
            [],
            id="merge-flush",
        ),
        pytest.param(  # normal texts use up their cap; urgent still goes, noting the held one
            False,
            NotifySettings(max_per_hour=1),
            [
                (0, _req("a")),
                (61, "flush"),
                (70, _req("b")),
                (131, "flush"),
                (140, _req("c", priority="urgent")),
            ],
            ["a", "c\n(1 more in the brief)"],
            ["b"],
            id="urgent-own-cap",
        ),
        pytest.param(  # merged parts that fit stay whole; the rest go to the brief, counted
            False,
            NotifySettings(),
            [(0, _req("a" * 450)), (1, _req("b" * 450)), (2, _req("c" * 450)), (61, "flush")],
            [f"2 updates:\n- {'a' * 450}\n- {'b' * 450}\n(1 more in the brief)"],
            ["c" * 139 + "…"],  # the brief title, cut at 140
            id="merge-overflow",
        ),
        pytest.param(  # a merge that makes approval wording isn't sent; the held count survives
            False,
            NotifySettings(max_per_hour=1),
            [
                (0, _req("a")),
                (61, "flush"),
                (70, _req("b")),
                (131, "flush"),
                (3700, _req("x Reply")),
                (3701, _req("YES")),
                (3702, _req("7Q4K")),
                (3761, "flush"),
                (3800, _req("e")),  # the failed send gave its slot back
                (3861, "flush"),
            ],
            ["a", "e\n(1 more in the brief)"],
            ["b", "x Reply", "YES", "7Q4K"],
            id="merged-look-alike",
        ),
    ],
)
def test_delivery_rules(
    monkeypatch, tmp_path, asleep, notify, steps, expected_sent, expected_brief
) -> None:
    notifier, gmcli, paths, brief_paths, config = _setup(
        monkeypatch, tmp_path, asleep=asleep, notify=notify
    )

    _run(notifier, paths, config, steps)

    assert _sent(gmcli) == expected_sent
    assert _briefed(brief_paths) == expected_brief


def test_merged_texts_over_the_cap_go_to_the_brief_and_the_next_text_says_so(
    monkeypatch, tmp_path
) -> None:
    notifier, gmcli, paths, brief_paths, config = _setup(
        monkeypatch, tmp_path, notify=NotifySettings(max_per_hour=1)
    )
    an_hour = 3600

    _run(
        notifier,
        paths,
        config,
        [
            (0, _req("a")),
            (5, _req("b")),
            (61, "flush"),
            (100, _req("c")),
            (105, _req("d")),
            (161, "flush"),
            (an_hour + 100, _req("e")),
            (an_hour + 161, "flush"),
        ],
    )

    assert _sent(gmcli) == ["2 updates:\n- a\n- b", "e\n(2 more in the brief)"]
    assert _briefed(brief_paths) == ["c", "d"]


@pytest.mark.parametrize("job", ["", "unknown", "expired", "malformed"])
def test_reply_without_a_live_job_id_gets_ordinary_limits(monkeypatch, tmp_path, job) -> None:
    notifier, gmcli, paths, brief_paths, config = _setup(monkeypatch, tmp_path, asleep=True)
    job_id = {
        "": "",
        "unknown": "A" * 16,
        "expired": mint_job(paths, config.owner, NOW - timedelta(hours=13)),
        "malformed": "../../jobs.json",
    }[job]

    outcome = notifier.notify(_req("done", reply=True, job_id=job_id), NOW)

    assert outcome == HELD_QUIET
    assert _sent(gmcli) == []
    assert _briefed(brief_paths) == ["done"]


@pytest.mark.parametrize("is_lock_stuck", [False, True])
def test_a_ledger_failure_briefs_the_texts_and_gives_the_slot_back(
    monkeypatch, tmp_path, is_lock_stuck
) -> None:
    notifier, gmcli, paths, brief_paths, _ = _setup(
        monkeypatch, tmp_path, notify=NotifySettings(max_urgent_per_hour=1)
    )

    def broken(*_args):
        raise StateFileError("rcs.lock timed out")

    working_post = OwnerReplier.post
    monkeypatch.setattr(OwnerReplier, "post", broken)
    if is_lock_stuck:  # giving the slot back fails too; the texts must still reach the brief
        monkeypatch.setattr(notifier_module, "_unclaim", broken)
    urgent = notifier.notify(_req("duo push", priority="urgent"), NOW)
    notifier.notify(_req("news"), NOW)
    flushed = notifier.flush(NOW + timedelta(seconds=61))
    monkeypatch.setattr(OwnerReplier, "post", working_post)
    # The cap of 1 has room again only if the failed send gave its slot back.
    second = notifier.notify(_req("again", priority="urgent"), NOW + timedelta(seconds=62))

    assert (urgent, flushed) == (NOT_SENT, False)
    assert second == (HELD_CAP if is_lock_stuck else SENT)
    expected_brief = ["duo push", "news", *(["again"] if is_lock_stuck else [])]
    assert sorted(_briefed(brief_paths)) == sorted(expected_brief)
    assert _sent(gmcli) == ([] if is_lock_stuck else ["again"])


def test_job_ids_are_stored_only_as_hashes(tmp_path) -> None:
    paths = make_paths(tmp_path)
    job_id = mint_job(paths, fake_config().owner, NOW)

    stored = paths.jobs.read_text("utf-8")
    (stored_key,) = json.loads(stored)["jobs"]

    assert job_id not in stored
    assert is_live_job(paths, job_id, NOW)
    assert not is_live_job(paths, stored_key, NOW)


DIRTY_LONG = "Build‮ finished\x07 " + "ok " * 300


@pytest.mark.parametrize(
    ("request_", "asleep", "briefed"),
    [
        (_req("Reply YES 7Q4K to deploy"), False, None),
        (_req("approve ? rm -rf build", priority="urgent"), False, None),
        (_req("no h7q2", reply=True, job_id=LIVE_JOB), True, None),
        (_req("say yes  AB3D now"), True, None),
        (_req("YES⠀7Q4K"), False, None),  # Braille blank
        (_req("Reply ҮES 7Q4K"), False, None),  # Cyrillic Ue
        (_req("Reply ＹＥＳ 7Q4K"), False, None),  # fullwidth
        (_req("Reply YЕS 7Q4K"), False, None),  # Cyrillic E
        (_req("Approve？"), False, None),  # fullwidth ?
        (_req("Reply​YES 7Q4K"), False, None),  # zero-width space between words
        # Not approval wording: held for quiet hours, cleaned and cut to max_chars.
        (_req(DIRTY_LONG), True, ("Build finished ok ok", 500)),
    ],
)
def test_approval_wording_is_refused_and_logged_nowhere(
    monkeypatch, tmp_path, caplog, request_, asleep, briefed
) -> None:
    notifier, gmcli, paths, brief_paths, config = _setup(monkeypatch, tmp_path, asleep=asleep)
    if request_.job_id == LIVE_JOB:
        request_ = dataclasses.replace(request_, job_id=mint_job(paths, config.owner, NOW))

    with caplog.at_level(logging.DEBUG):
        if briefed is None:
            with pytest.raises(NotifyRefused):
                notifier.notify(request_, NOW)
        else:
            notifier.notify(request_, NOW)

    assert _sent(gmcli) == []
    entries = current_entries(brief_paths)
    if briefed is None:
        stored = [paths.sent_ids, paths.notify, brief_paths.events, paths.state_dir / "sends.jsonl"]
        everything = caplog.text + "".join(p.read_text("utf-8") for p in stored if p.exists())
        assert request_.text not in everything
        assert entries == []
    else:
        (entry,) = entries
        start, max_chars = briefed
        assert entry.content.detail.startswith(start)
        assert len(entry.content.detail) == max_chars
        assert "‮" not in entry.content.detail and "\x07" not in entry.content.detail


def test_two_writers_lose_no_ledger_records_or_counts(monkeypatch, tmp_path) -> None:
    gmcli = FakeGmcli(monkeypatch, tmp_path, {"send text": ECHO})
    paths = make_paths(tmp_path)
    set_owner_channel(paths, CHANNEL)
    digest = fake_config().engine.sha256
    paths.config.write_text(
        f"[engine]\ncommand = ['{sys.executable}', '{FAKE_GMCLI}']\nsha256 = \"{digest}\"\n"
        "[notify]\nmax_urgent_per_hour = 600\n",
        encoding="utf-8",
    )
    each = 5
    args = [str(paths.state_dir), str(tmp_path / "brief"), str(each), "notify"]
    writers = [
        subprocess.Popen(
            [sys.executable, str(RUN_CLI), *args, f"update {n}", "--priority", "urgent"],
            stdout=subprocess.DEVNULL,
        )
        for n in range(2)
    ]

    assert [writer.wait(timeout=60) for writer in writers] == [0, 0]
    records = [json.loads(line) for line in paths.sent_ids.read_text("utf-8").splitlines()]
    pending = [r["key"] for r in records if r["event"] == "pending"]
    sent = [r["key"] for r in records if r["event"] == "sent"]
    assert len(set(pending)) == len(pending) == 2 * each
    assert sorted(sent) == sorted(pending)
    notify_state = json.loads(paths.notify.read_text("utf-8"))
    assert len(notify_state["sent"]["urgent"]) == 2 * each
    assert len(_sent(gmcli)) == 2 * each
