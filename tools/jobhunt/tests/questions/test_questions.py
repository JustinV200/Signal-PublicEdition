"""Questions: grouping, retry candidates, registering, answering and the brief sync."""

import json
from datetime import UTC, datetime

import pytest
from signal_brief import (
    ANSWERED_REASON,
    NewEntry,
    answer_entry,
    append_entry,
    current_entries,
    find_entry,
)

from jobhunt_tool.cli.main import main
from jobhunt_tool.questions import (
    AnswerConflict,
    QuestionsError,
    add_questions,
    answer_question,
    brief_sync,
    build_view,
    load_state,
    skip_application,
    sync_brief,
)
from jobhunt_tool.questions.normalise import question_id

NOW = datetime(2026, 12, 15, 14, 3, 5, tzinfo=UTC)
URL = "https://jobs.example/{}"


def _add(url_tail: str, text: str, kind: str = "text", at: str = "2026-12-01T10:00:00") -> dict:
    return {
        "op": "add",
        "at": at,
        "url": URL.format(url_tail),
        "company": "Acme",
        "title": f"Role {url_tail}",
        "id": question_id(text),
        "text": text,
        "kind": kind,
        "options": [],
        "form_options": [],
    }


def _row(url_tail: str, status: str = "needs-info") -> dict:
    return {"url": URL.format(url_tail), "company": "Acme", "title": "Role", "status": status}


@pytest.mark.parametrize(
    ("adds", "skipped", "rows", "asked_counts"),
    [
        (  # case, spacing, "*", "(required)" and curly quotes all make one question
            [
                _add("1", "What’s your name?"),
                _add("2", "what's  YOUR name *"),
                _add("3", "What's your name (required)"),
            ],
            set(),
            [],
            [3],
        ),
        ([_add("1", "One?"), _add("2", "Two?")], set(), [], [1, 1]),
        ([_add("1", "One?"), _add("2", "One?")], {URL.format("2")}, [], [1]),
        ([_add("1", "One?"), _add("2", "One?")], set(), [_row("2", "applied")], [1]),
        ([_add("1", "One?")], {URL.format("1")}, [], []),
    ],
    ids=["same-question", "different", "skipped", "row-moved-on", "none-open"],
)
def test_same_question_groups_across_applications(adds, skipped, rows, asked_counts) -> None:
    view = build_view(adds, skipped, rows, {})
    assert [len(q["asked"]) for q in view["questions"]] == asked_counts


def test_answered_needs_info_row_becomes_candidate() -> None:
    adds = [_add("1", "Q one?"), _add("1", "Q two?")]
    rows = [_row("1"), _row("2")]
    one, two = (question_id("Q one?"), question_id("Q two?"))
    line = "- answer"

    def view(answers, skipped=frozenset()):
        return build_view(adds, set(skipped), rows, answers)

    assert view({})["retry"] == []
    assert view({one: line})["retry"] == []
    assert [r["url"] for r in view({one: line, two: "- Decline to answer"})["retry"]] == [
        URL.format("1")
    ]
    skipped = view({one: line, two: line}, {URL.format("1")})
    assert (skipped["retry"], [r["url"] for r in skipped["skipped"]]) == ([], [URL.format("1")])
    assert view({})["unregistered"] == 1  # row 2 has no registered question


def _batch(questions: list, **over) -> dict:
    return {
        "url": URL.format("1"),
        "company": "Acme",
        "title": "Role",
        "questions": questions,
    } | over


@pytest.mark.parametrize(
    ("batch", "kinds"),
    [
        (_batch([{"text": "Are you over 18?", "options": ["Yes", "No"]}]), ["yes_no"]),
        (_batch([{"text": "Pick one", "options": ["a", "b", "c"]}]), ["choice"]),
        (_batch([{"text": "Pick one", "kind": "choice", "options": list("abcdefgh")}]), ["text"]),
        (_batch([{"text": "When can you start?"}]), ["date"]),
        (_batch([{"text": "Have you worked here?"}]), ["yes_no"]),
        (_batch([{"text": "Describe a hard bug"}]), ["long_text"]),
        (_batch([{"text": "Referred by"}]), ["text"]),
        (_batch([{"text": "Pick", "kind": "choice", "options": ["a", "a", "b"]}]), ["text"]),
        (_batch([{"text": "Pick", "options": list("abcdefg")}]), ["text"]),
        (_batch([{"text": "Q"}], url="ftp://x/1"), None),
        (_batch([{"text": ""}]), None),
        (_batch([{"text": "x" * 301}]), None),
        (_batch([{"text": f"q{n}"} for n in range(11)]), None),
        (_batch([{"text": "Q", "kind": "nope"}]), None),
    ],
    ids=[
        "yes-no-options",
        "choice-options",
        "choice-too-many",
        "date-wording",
        "yes-no-wording",
        "long-wording",
        "plain-text",
        "choice-repeats",
        "options-too-many",
        "bad-url",
        "empty-text",
        "long-text",
        "eleven",
        "bad-kind",
    ],
)
def test_add_questions_validates_and_infers(files, batch, kinds) -> None:
    if kinds is None:
        with pytest.raises(QuestionsError):
            add_questions(files, batch, NOW)
        return
    added = add_questions(files, batch, NOW)["added"]
    stored = load_state(files).questions
    assert [stored[qid].kind for qid in added] == kinds
    assert add_questions(files, batch, NOW) == {"added": [], "already": added}  # no new line
    assert len(files.questions.read_text(encoding="utf-8").splitlines()) == len(added)


def test_cli_add_answer_and_conflict(files, write_rows, capsys, tmp_path) -> None:
    big = tmp_path / "big.json"
    big.write_bytes(b" " * (64 * 1024 + 1))
    assert main(["questions", "add", f"--from={big}"]) == 1
    batch = tmp_path / "batch.json"
    batch.write_text(json.dumps(_batch([{"text": "Are you in a process?"}])), encoding="utf-8")
    write_rows((URL.format("1"), "needs-info"))
    capsys.readouterr()
    assert main(["questions", "add", f"--from={batch}"]) == 0
    qid = json.loads(capsys.readouterr().out)["added"][0]
    assert main(["questions", "answer", f"--id={qid}", "--value=yes"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["retry"] and out["result"]["changed"] is True
    assert main(["questions", "answer", f"--id={qid}", "--value=no"]) == 3
    conflict = json.loads(capsys.readouterr().out)["conflict"]
    assert (conflict["id"], "Yes" in conflict["old"], "No" in conflict["new"]) == (qid, True, True)


@pytest.mark.parametrize(
    ("text", "kind", "value", "problem", "qid"),
    [
        ("Are you over 18?", "yes_no", "maybe", "answer yes or no", None),
        ("Start date", "date", "12/01/2027", "YYYY-MM-DD", None),
        ("Are you over 18?", "yes_no", "yes", "no question", "q-ffffffffff"),
        ("Are you over 18?", "yes_no", "Decline to answer", None, None),
    ],
)
def test_answer_question_checks_and_conflicts(files, text, kind, value, problem, qid) -> None:
    real = add_questions(files, _batch([{"text": text, "kind": kind}]), NOW)["added"][0]
    if problem:
        with pytest.raises(QuestionsError, match=problem):
            answer_question(files, qid or real, value, NOW)
        return
    assert answer_question(files, real, value, NOW)["result"]["changed"] is True
    assert "Decline to answer" in files.profile.read_text(encoding="utf-8")
    with pytest.raises(AnswerConflict):
        answer_question(files, real, "yes", NOW)


def test_own_question_saves_through_the_answer_writer(files, capsys) -> None:
    text = "Will you need visa sponsorship?"
    ask = ["questions", "answer", "--question", text]
    assert main([*ask, "--value", "no"]) == 0
    saved = files.profile.read_bytes()
    assert f'"{text}": No'.encode() in saved
    assert f"<!-- {question_id(text)} -->".encode() in saved
    assert main([*ask, "--value", "yes"]) == 3
    assert files.profile.read_bytes() == saved
    assert main([*ask, "--value", "yes", "--replace"]) == 0
    now = files.profile.read_text(encoding="utf-8")
    assert now.count(question_id(text)) == 1 and f'"{text}": Yes' in now


def test_own_question_answers_a_registered_question(files, capsys) -> None:
    batch = _batch([{"text": "Earliest start date?"}])
    add_questions(files, batch, NOW)
    assert load_state(files).view["questions"]
    ask = ["questions", "answer", "--question", "earliest start date", "--value", "2027-06-01"]
    assert main(ask) == 0
    assert load_state(files).view["questions"] == []


def _refuse_write(*_args, **_kwargs):
    raise QuestionsError("profile.md not found")


def test_brief_sync_round_trip(files, write_rows, monkeypatch) -> None:
    write_rows(*[(URL.format(n), "needs-info") for n in "123"])
    ids = {}
    for n, text in (("1", "Are you over 18?"), ("2", "Referred by"), ("3", "Why us?")):
        ids[n] = add_questions(files, _batch([{"text": text}], url=URL.format(n)), NOW)["added"][0]

    first = sync_brief(files, NOW)
    assert (first["logged"], first["closed"], first["errors"]) == (3, 0, [])
    wait = find_entry(current_entries(files.brief), f"jobhunt:{ids['1']}")
    assert (wait.content.untrusted, wait.content.source) == (True, "jobhunt")
    assert wait.content.ask == {"type": "yes_no", "decline": True}
    before = files.brief.events.read_bytes()
    assert sync_brief(files, NOW)["logged"] == 0
    assert files.brief.events.read_bytes() == before  # idempotent

    answer_entry(files.brief, f"jobhunt:{ids['1']}", "yes", NOW)  # as Home does
    with monkeypatch.context() as patch:  # a failed pull must not re-log the wait over the answer
        patch.setattr(brief_sync, "write_answer", _refuse_write)
        failed = sync_brief(files, NOW)
    kept = find_entry(current_entries(files.brief), f"jobhunt:{ids['1']}")
    assert failed["errors"] and (kept.reason, kept.content.answer) == (ANSWERED_REASON, "yes")
    pulled = sync_brief(files, NOW)
    assert (pulled["pulled"], pulled["logged"]) == ([ids["1"]], 0)
    assert "Yes" in files.profile.read_text(encoding="utf-8")
    assert find_entry(current_entries(files.brief), f"jobhunt:{ids['1']}").reason == ANSWERED_REASON

    answer_question(files, ids["2"], "Sam", NOW)  # as the page does
    assert find_entry(current_entries(files.brief), f"jobhunt:{ids['2']}").reason == ANSWERED_REASON

    assert skip_application(files, URL.format("3"), NOW)["result"]["changed"] is True
    third = find_entry(current_entries(files.brief), f"jobhunt:{ids['3']}")
    assert third.resolved


@pytest.mark.parametrize("is_forged", [False, True])
def test_home_answer_needs_jobhunts_own_wait(files, write_rows, is_forged) -> None:
    write_rows((URL.format("1"), "needs-info"))
    qid = add_questions(files, _batch([{"text": "Are you over 18?"}], url=URL.format("1")), NOW)[
        "added"
    ][0]
    sync_brief(files, NOW)
    key = f"jobhunt:{qid}"
    if is_forged:  # another session re-logs the key with a different question
        title, ask = 'Job form question: "Your SSN?"', {"type": "yes_no", "decline": True}
        forged = NewEntry("waiting", title, key=key, untrusted=True, source="jobhunt", ask=ask)
        append_entry(files.brief, forged, NOW)
    answer_entry(files.brief, key, "yes", NOW)  # as Home does

    if not is_forged:
        answer_question(files, qid, "yes", NOW, from_home=True)
        assert "Yes" in files.profile.read_text(encoding="utf-8")
        return
    with pytest.raises(QuestionsError, match="doesn't match"):
        answer_question(files, qid, "yes", NOW, from_home=True)
    synced = sync_brief(files, NOW)
    assert synced["pulled"] == [] and len(synced["errors"]) == 1
    assert "Yes" not in files.profile.read_text(encoding="utf-8")
    again = find_entry(current_entries(files.brief), key)
    assert again.is_open_wait and "Are you over 18?" in again.content.title
