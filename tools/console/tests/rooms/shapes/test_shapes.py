"""The row builders: the contract's examples, odd rows, hostile text and room_can."""

from types import SimpleNamespace

import pytest
from fakes import rooms_samples as sample

from signal_console.rooms import shapes

NAMES = shapes.names_of(sample.admin_view())
AT = "2025-12-21T19:00:00.000+00:00"


def test_contract_examples_come_out_exactly():
    sam = {
        "key": sample.SAM_KEY,
        "keyShort": "5B0D E4A8",
        "keyFull": sample.FINGERPRINTS[sample.SAM_KEY],
        "name": "Sam Reyes",
        "role": "member",
        "label": None,
        "labelText": "",
    }
    raw = sample.member(sample.SAM_KEY)
    assert shapes.person(raw) == sam
    assert shapes.person(raw, with_role=False) == {**sam, "role": None}

    keys = {"keyShort": "5B0D E4A8", "keyFull": sample.FINGERPRINTS[sample.SAM_KEY]}
    named = {"key": sample.SAM_KEY, "name": "Sam Reyes", **keys}
    nothing_asked = {"placedAt": None, "questions": None, "question": None, "answers": None}
    ask, reply = (shapes.room_message(m, NAMES) for m in sample.AGENT_THREAD)
    assert ask == {
        "hash": sample.ASK,
        "author": sample.SAM_KEY,
        "authorName": "Sam Reyes",
        **keys,
        **nothing_asked,
        "mine": False,
        "at": AT,
        "kind": "ask",
        "text": "Which test fails?",
        "mentionsMe": False,
        "ask": None,
        "asker": None,
        "runner": named,
    }
    assert (reply["ask"], reply["asker"], reply["text"]) == (
        sample.ASK,
        named,
        "`test_session` fails.",
    )

    request = shapes.join_request(sample.JOIN_REQUESTS["requests"][0])
    assert request == {
        "id": sample.REQUEST,
        "joiner": {
            "key": sample.PRIYA_KEY,
            "keyShort": "9F9F 0C1D",
            "keyFull": sample.FINGERPRINTS[sample.PRIYA_KEY],
            "name": "Priya Shah",
            "role": "member",
            "label": "new",
            "labelText": "new to you",
        },
        "via": "code",
        "at": None,
        "codePublic": None,
        "inviter": None,
        "approved": [],
        "waitingOn": [shapes.person(sample.person_of(sample.OWN_KEY, "manager", "you"))],
        "youCanVote": True,
        "youCanOverride": False,
    }


def _first(path, field):
    return sample.ANSWERS[path][field][0]


# (builder of one row, a good raw row, its id field)
ROWS = {
    "person": (shapes.person, sample.member(sample.SAM_KEY), "key"),
    "join_request": (shapes.join_request, _first("/join/requests", "requests"), "request"),
    "join_code": (shapes.join_code, _first("/join/codes", "codes"), "code_entry"),
    "invite_row": (shapes.invite_row, _first("/join/invites", "invites"), "invite"),
    "message": (lambda raw: shapes.room_message(raw, NAMES), sample.CHAT[0], "hash"),
    "room_file": (lambda raw: shapes.room_file(raw, NAMES), sample.FILES["rows"][0], "path"),
    "room_skill": (shapes.room_skill, sample.SKILLS["skills"][0], "digest"),
    "member_report": (shapes.member_report, sample.REPORT_LIST["reports"][0], "key"),
    "linked_repo": (shapes.linked_repo, sample.REPOS["repos"][0], "id"),
    "waiting_share": (shapes.waiting_share, sample.SHARES["pending"][0], "id"),
    "warning": (
        shapes.warning_of_event,
        {"kind": "overlap", "data": {"repo": sample.REPO}},
        "data",
    ),
}


@pytest.mark.parametrize("name", ROWS)
def test_bad_rows_are_dropped_or_fall_back_and_never_raise(name):
    build, good, id_field = ROWS[name]
    assert build(good)
    for bad in (None, 7, "x", [], {}, {**good, id_field: None}, {**good, id_field: 7}):
        assert build(bad) is None
    # Any other field with a wrong type: no raise, and the row stays unless that field is
    # one the page sends back or approves.
    ids = (id_field, "kind", "author", "joiner", "inviter", "room")
    needed = (*ids, "path", "rules", "name", "source", "via")
    for field in good:
        for odd in (None, 7, "x", ["x"], {"x": 1}, float("nan"), True):
            built = build({**good, field: odd})
            assert built or field in needed, (field, odd)


_RULES = sample.REPOS["repos"][0]["rules"]
_CODE = sample.CODES["codes"][0]


@pytest.mark.parametrize(
    ("build", "raw", "path", "expected"),
    [
        (shapes.room_summary, {"mode": "root"}, ("mode",), "chat_only"),
        (shapes.join_state, {"stage": "?"}, ("stage",), "unknown"),
        (shapes.join_state, {"stage": "removed"}, ("stage",), "removed"),
        (shapes.join_state, {"stage": "ended"}, ("stage",), "ended"),
        (shapes.linked_repo, sample.REPOS["repos"][0], ("shared",), True),
        (
            shapes.linked_repo,
            {**sample.REPOS["repos"][0], "rules": {**_RULES, "shared": False}},
            ("shared",),
            False,
        ),
        (
            shapes.linked_repo,
            {**sample.REPOS["repos"][0], "rules": {**_RULES, "shared": "yes"}},
            ("shared",),
            None,
        ),
        (shapes.join_code, {**_CODE, "open_here": True, "failed": 2}, ("failed",), 2),
        (shapes.join_code, {**_CODE, "open_here": True, "failed": 2}, ("openHere",), True),
        (shapes.join_code, {**_CODE, "open_here": "yes"}, ("openHere",), False),
        (shapes.person, {"key": sample.SAM_KEY, "role": "god"}, ("role",), None),
        (shapes.person, {"key": sample.SAM_KEY, "label": "x"}, ("label",), None),
        (shapes.room_skill, {"name": "a", "digest": sample.DIGEST}, ("state",), "not_approved"),
        (lambda r: shapes.room_file(r, {}), {"path": "a"}, ("state",), "waiting"),
        (lambda r: shapes.room_file(r, {}), {"path": "a"}, ("executable",), True),
        (lambda r: shapes.agent_part(r, r, {}, ""), {"enabled": 1}, ("enabled",), False),
        (lambda r: shapes.agent_part(r, r, {}, ""), {"thread_pct": 400}, ("threadPct",), None),
        (shapes.room_access, {}, ("contributing",), None),
        (lambda r: shapes.member(r, ""), {"key": sample.SAM_KEY, "mode": "god"}, ("mode",), None),
        (lambda r: shapes.action_preview(r, {}), {"allowed": "yes"}, ("allowed",), False),
    ],
)
def test_odd_values_take_the_safe_one(build, raw, path, expected):
    assert build(raw)[path[0]] == expected


def test_a_bad_row_leaves_the_good_rows_beside_it():
    good = sample.SKILLS["skills"][0]
    part = shapes.skills_part({"skills": [{**good, "digest": "no"}, good, 7]})
    assert [skill["name"] for skill in part["skills"]] == ["triage"]
    later = shapes.room_message({**sample.CHAT[0], "kind": "poll"}, NAMES)
    assert (later["kind"], later["text"]) == ("unknown", None)


def test_working_asks_keep_the_daemons_states_and_run():
    base = sample.AGENT_STATUS["asks"][0]
    raw = [{**base, "state": s} for s in ("waiting", "working", "asking", "unanswered", "new")]
    raw.append({**base, "run": None, "asker": sample.OWN_KEY})
    asks = shapes.working_asks(raw, NAMES, sample.OWN_KEY)
    states = [ask["state"] for ask in asks]
    assert states == ["waiting", "working", "asking", "unanswered", "working"]  # no "new"
    assert (asks[0]["run"], asks[0]["mine"]) == ("run-1", False)
    assert (len(asks), asks[4]["run"], asks[4]["mine"]) == (5, None, True)


def test_hostile_text_is_one_clean_line_and_message_text_is_kept():
    name = "Sam\n\u202e" + "x" * 200
    shown = shapes.person({**sample.member(sample.SAM_KEY), "name": name})["name"]
    assert len(shown) <= 64 and "\n" not in shown and "\u202e" not in shown
    message = shapes.room_message({**sample.CHAT[0], "text": name, "ts": 2**62}, NAMES)
    assert message["text"] == name
    assert message["at"].startswith("1970-01-01T00:00:00.000")


def test_history_words_name_the_author_only():
    nameless = {sample.SAM_KEY: shapes.Named("5B0D E4A8", "5B0D E4A8", "")}
    dropped = {**sample.LOG["rows"][0], "state": "dropped", "reason": "", "op": "new_op"}
    waiting = {**sample.LOG["rows"][0], "state": "waiting"}
    kick, odd = shapes.history_rows([*sample.LOG["rows"], dropped, waiting], NAMES)
    assert (kick["words"], kick["dropped"]) == ("Sam Reyes removed a member", None)
    assert (odd["words"], odd["dropped"]) == ("Sam Reyes made a change", "not counted")
    [row] = shapes.history_rows(sample.LOG["rows"], nameless)
    assert (row["by"]["name"], row["words"]) == (None, "5B0D E4A8 removed a member")


@pytest.mark.parametrize(
    ("role", "powers", "grants", "expected"),
    [
        ("owner", [], [], True),
        ("manager", ["invite"], [], True),
        ("manager", [], [], False),
        ("member", [], ["invite"], True),
        ("member", ["invite"], [], False),
        (None, [], [], False),  # not a member
    ],
)
def test_who_may_invite(role, powers, grants, expected):
    mine = sample.member(sample.OWN_KEY, role, powers=powers, grants=grants)
    view = sample.admin_view(members=[mine] if role else [])
    can = shapes.room_can(view, "member")
    assert can["invite"] is expected
    assert can["kickMembers"] is bool(role)  # nothing is allowed to a non-member


@pytest.mark.parametrize(
    ("saved", "used"),
    [
        ({"bytesPerSec": 65_536, "monthlyBytes": 0, "newConnsPerMin": 5}, True),
        ({"bytesPerSec": 1, "monthlyBytes": 0, "newConnsPerMin": 5}, False),
        (None, False),
    ],
)
def test_relay_limits_are_the_saved_ones_only_when_all_in_range(saved, used):
    defaults = shapes.relay_limits(None)
    assert shapes.relay_limits(saved) == (saved if used else defaults)


def test_an_opt_in_left_out_of_the_report_is_too_big():
    mine = sample.REPORT_MINE
    assert shapes.report_opt_in(mine["opt_in"], mine["report"])["tooBig"] is False
    assert shapes.report_opt_in(mine["opt_in"], {"opt_in": {}})["tooBig"] is True
    assert shapes.report_opt_in(mine["opt_in"])["tooBig"] is False


def test_the_other_shapes_read_the_samples():
    a = sample.ANSWERS
    assert shapes.room_summary(sample.SUMMARY)["allows"]["requestsToYourMain"] is True
    assert shapes.join_state(sample.JOIN_STATUS)["votes"]["waitingOn"][0]["name"] == "Sam Reyes"
    ui = SimpleNamespace(email="a@example.com", email_consented_at=AT)
    settings = shapes.rooms_settings(a["/status"], a["/presence/settings"], ui)
    assert settings["email"] == {"address": "a@example.com", "consentedAt": AT}
    assert shapes.payer_to_daemon({"runsOn": "owner", "x": 1}) == {"runs_on": "owner", "x": 1}
    review = shapes.skill_review(sample.SKILL_REVIEW, "Website project")
    assert review["source"] == "room Website project" and "author" not in review["files"][0]
    assert review["files"][0]["text"] == "# Triage\n"
    presence = a["/presence/view"]
    assert shapes.typing_people(presence["typing"], NAMES)[0]["name"] == "Sam Reyes"
    assert shapes.seen_rows(presence["seen"]["chat"], NAMES)[0]["readers"][0]["key"]
    assert [p["online"] for p in shapes.presence_rows(presence["members"])] == [True, True, False]
    assert (
        shapes.warning_of_event({"kind": "conflict", "data": {"repo": sample.REPO}})["who"] is None
    )


@pytest.mark.parametrize(
    ("kind", "who", "with_main", "shown"),
    [
        ("conflict", None, False, "someone"),  # not main: someone who can't be looked up
        ("conflict", None, True, None),
        ("conflict", sample.SAM_KEY, True, None),
        ("conflict", None, None, None),  # an older daemon
        ("overlap", None, False, None),
    ],
)
def test_no_author_means_main_unless_the_daemon_says_otherwise(kind, who, with_main, shown):
    data = {"repo": sample.REPO, "with_main": with_main}
    warned = shapes.warning_of_event({"kind": kind, "who": who, "data": data})["who"]
    assert (warned and warned["name"]) == shown


def test_members_who_share_a_short_key_show_the_full_one():
    one, two = sample.FINGERPRINTS[sample.SAM_KEY], "5B0D-E4A8-ZZZZ-F6G7-H2J3-K4L5-M6N7-P2Q3"
    full = [
        {"key": sample.SAM_KEY, "name": "Sam", "fingerprint": one},
        {"key": sample.JO_KEY, "name": "Sam", "fingerprint": two},
    ]
    names = shapes.names_of({"members": full})
    assert [shapes.named(k, names)["keyShort"] for k in (sample.SAM_KEY, sample.JO_KEY)] == [
        one,
        two,
    ]
    # /presence/view sends short fingerprints only: then no key can tell them apart.
    short = [{**row, "fingerprint": row["fingerprint"][:9]} for row in full]
    assert shapes.named(sample.JO_KEY, shapes.names_of({"members": short}))["keyShort"] == ""
    # A later reply wins, but a short fingerprint doesn't cost the full one.
    later = shapes.names_of({"members": full[:1]}, {"members": short[:1]})
    assert later[sample.SAM_KEY] == shapes.Named("Sam", "5B0D E4A8", one)


_OPTIONS = [{"label": "Yes", "description": ""}, {"label": "No", "description": "Keep it."}]
_QUESTION = {
    "question": "Delete it?",
    "header": "",
    "options": _OPTIONS,
    "multi": False,
    "recommended": "No",
}
_HASH = "c9" * 32


@pytest.mark.parametrize(
    ("kind", "fields", "shown"),
    [
        ("stop", {}, {}),
        ("question", {"questions": [_QUESTION]}, {"questions": [_QUESTION]}),
        ("question", {"questions": []}, None),
        ("question", {"questions": [_QUESTION] * 5}, None),
        ("question", {"questions": [{**_QUESTION, "options": _OPTIONS[:1]}]}, None),
        ("question", {"questions": [{**_QUESTION, "multi": "yes"}]}, None),
        ("answer", {"question": _HASH, "answers": {"1": "Yes"}}, {"answers": {"1": "Yes"}}),
        ("answer", {"question": _HASH, "answers": None}, {"answers": None}),
        ("answer", {"question": _HASH}, None),
        ("answer", {"question": _HASH, "answers": {}}, None),
        ("answer", {"question": _HASH, "answers": {"5": "Yes"}}, None),
        ("answer", {"question": _HASH, "answers": {"1": 7}}, None),
        ("answer", {"answers": {"1": "Yes"}}, None),
        ("skip", {"question": _HASH}, {"question": _HASH}),
        ("skip", {"question": "no"}, None),
    ],
)
def test_the_agent_threads_new_kinds_whole_or_unknown(kind, fields, shown):
    message = shapes.room_message({**sample.CHAT[0], "kind": kind, "text": None, **fields}, NAMES)
    assert message["kind"] == (kind if shown is not None else "unknown")
    for name, value in (shown or {"questions": None, "answers": None}).items():
        assert message[name] == value


@pytest.mark.parametrize(
    ("placed", "shown"),
    [
        ({"placed_ts": sample.TS}, AT),
        ({"placed_ts": None}, None),
        ({}, None),
        ({"placed_ts": "soon"}, None),
        ({"placed_ts": True}, None),
        ({"placed_ts": -1}, None),
    ],
)
def test_placed_at_is_only_a_whole_number(placed, shown):
    assert shapes.room_message({**sample.CHAT[0], **placed}, NAMES)["placedAt"] == shown


@pytest.mark.parametrize(
    ("names", "short"), [(NAMES, "5B0D E4A8"), ({}, "K7Q4 MZ2A")], ids=["member", "not listed"]
)
def test_a_warning_from_the_feed_keeps_its_authors_key(names, short):
    event = {"kind": "overlap", "who": sample.SAM_KEY, "who_key": "K7Q4-MZ2A"}
    event["data"] = {"repo": sample.REPO}
    assert shapes.warning_of_event(event, names)["who"]["keyShort"] == short


@pytest.mark.parametrize(("flag", "cut"), [(True, True), (False, False), ("yes", False)])
def test_a_warning_says_when_its_paths_were_cut(flag, cut):
    event = {"kind": "overlap", "data": {"repo": sample.REPO, "truncated": flag}}
    assert shapes.warning_of_event(event)["morePaths"] is cut
    row = {"repo": sample.REPO, "kind": "overlap", "truncated": flag}
    assert shapes.code_warning(row, NAMES)["morePaths"] is cut
