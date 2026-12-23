"""What is sent back arrives unchanged, and what a person approves is whole or unusable."""

import pytest
from fakes import rooms_samples as sample

from signal_console.rooms import shapes
from signal_console.rooms.reads.lookups import read_summary

NBSP = "\u00a0"
FILE = sample.SKILL_REVIEW["files"][0]


def _review(files):
    raw = {**sample.SKILL_REVIEW, "files": files, "file_count": len(files)}
    return shapes.skill_review(raw, "Website project")


def test_a_whole_review_keeps_its_digest():
    binary = {**FILE, "path": f"my{NBSP}data.bin", "binary": True, "text": None}
    review = _review([FILE, binary])
    assert (review["digest"], review["fileCount"]) == (sample.DIGEST, 2)
    assert [f["path"] for f in review["files"]] == ["SKILL.md", f"my{NBSP}data.bin"]


@pytest.mark.parametrize(
    "bad",
    [
        {**FILE, "path": NBSP, "text": "evil"},  # a file named with one no-break space
        {**FILE, "text": None},
        {**FILE, "binary": True},  # text that would not be shown
        7,
    ],
)
def test_a_file_that_cant_be_shown_stays_and_blocks_the_review(bad):
    review = _review([FILE, bad])
    assert (review["digest"], review["fileCount"], len(review["files"])) == ("", 2, 2)
    assert "can't be shown" in review["files"][1]["note"]


def test_a_review_with_no_files_is_blocked():
    assert _review([])["digest"] == ""


@pytest.mark.parametrize("path", [NBSP, "my  notes.txt", "Shot 3.04\u202fPM.png"])
def test_a_file_path_is_never_rewritten(path):
    row = shapes.room_file({**sample.FILES["rows"][0], "path": path}, {})
    assert row["path"] == path


def test_sharing_rules_survive_a_round_trip_or_the_repo_is_unusable():
    good = sample.REPOS["repos"][0]
    rules = {"branches": ["a"], "folders": [f"x{NBSP}y"], "exclude": ["my  secrets/"]}
    raw = {**good, "rules": {**good["rules"], **rules}}
    shaped = shapes.linked_repo(raw)["rules"]
    assert {field: shaped[field] for field in rules} == rules
    for field, odd in (("exclude", ["ok", 7]), ("exclude", None), ("branches", "main")):
        assert shapes.linked_repo({**good, "rules": {**good["rules"], field: odd}}) is None
    assert shapes.linked_repo({**good, "rules": {**good["rules"], "folders": ["a" * 201]}}) is None


def test_a_payer_nobody_asked_for_blocks_the_summary():
    # Nobody is named to pay when each asker's own machine runs.
    payer = {**sample.SUMMARY["payer"], "member": sample.person_of(sample.SAM_KEY)}
    assert shapes.room_summary({**sample.SUMMARY, "payer": payer})["hash"] == ""


async def test_a_field_beside_the_join_summary_blocks_it():
    async def hash_of(reply):
        class Reads:
            async def get(self, path):
                return reply

        return (await read_summary(Reads(), "join"))["summary"]["hash"]

    reply = {"ready": True, "summary": sample.SUMMARY}
    assert await hash_of(reply) == sample.SUMMARY["hash"]
    for extra in ({"warning": "The owner changed."}, {"text": ""}):
        assert await hash_of({**reply, **extra}) == ""


def test_a_model_we_do_not_show_yet_blocks_the_summary():
    assert shapes.room_summary({**sample.SUMMARY, "model": "opus"})["hash"] == ""


def test_a_room_name_that_shows_nothing_is_sent_as_empty():
    assert shapes.room_summary({**sample.SUMMARY, "name": "\u3164"})["name"] == ""


def test_a_note_on_a_text_file_blocks_the_review():
    assert _review([{**FILE, "note": "cut short"}])["digest"] == ""


def test_a_payer_is_whole_or_absent():
    payer = {"runs_on": "asker", "member": None, "include": [], "exclude": [sample.SAM_KEY]}
    assert shapes.payer(payer)["exclude"] == [sample.SAM_KEY]
    assert shapes.payer({**payer, "exclude": [sample.SAM_KEY, "x"]}) is None


@pytest.mark.parametrize(
    ("value", "shown"),
    [(None, "full_trust"), ("new", "chat_only")],  # only a missing mode falls through
)
def test_an_unknown_own_mode_is_the_least_trusted(value, shown):
    view = sample.admin_view()
    view["members"][1]["mode"] = value
    assert shapes.your_mode(view, {"own_mode": value}, "member") == shown


def test_odd_security_values_are_the_least_permissive():
    assert shapes.action_preview({}, {})["needsDialog"] is True
    settings = shapes.rooms_settings(
        {"relays": {"mode": "new", "urls": []}},
        {},
        type("Ui", (), {"email": None, "email_consented_at": None}),
    )
    assert settings["relays"]["mode"] == "custom"


def test_contract_member_example_comes_out_exactly():
    raw = sample.member(
        sample.SAM_KEY,
        grants=["invite"],
        mode="read_only_agent",
        opted_in=False,
        opt_in_text="Sam Reyes: still Read-only agent (hasn't opted in)",
    )
    presence = {"members": [{"key": sample.SAM_KEY, "online": True, "last_seen": 1_766_343_729}]}
    assert shapes.member(raw, sample.OWN_KEY, presence) == {
        "key": sample.SAM_KEY,
        "keyShort": "5B0D E4A8",
        "keyFull": sample.FINGERPRINTS[sample.SAM_KEY],
        "name": "Sam Reyes",
        "role": "member",
        "label": None,
        "labelText": "",
        "you": False,
        "online": True,
        "lastSeen": "2025-12-21T19:02:09.000+00:00",
        "grants": ["invite"],
        "powers": [],
        "mode": "read_only_agent",
        "optedIn": False,
        "optInText": "Sam Reyes: still Read-only agent (hasn't opted in)",
    }


def test_known_people_and_held_deletes():
    via = shapes.known_person(sample.INVITE_PEOPLE["people"][0])
    assert (via["rooms"], via["online"]) == ([{"id": sample.ROOM, "name": "Website project"}], None)
    assert shapes.held_deletes(sample.HELD_DELETES) is None
    held = shapes.held_deletes({"held": 21, "sample": [f"a{NBSP}b"]})
    assert held == {"count": 21, "sample": [f"a{NBSP}b"]}


def test_standing_and_warnings_when_only_part_is_readable():
    verdict = shapes.membership(*shapes.own_words("member", None, {"own_status": "kicked"}))
    assert shapes.standing(verdict, None, None, None)["state"] == "removed"
    peers = [{"kind": "member", "last_pull_ok": t} for t in (float("nan"), sample.TS, 2**62)]
    assert shapes.last_synced({"peers": peers}) == "2025-12-21T19:00:00.000+00:00"


def test_a_report_still_being_collected_says_so_and_is_not_too_big():
    mine = sample.REPORT_MINE
    waiting = shapes.report_opt_in(mine["opt_in"], None)
    assert (waiting["collecting"], waiting["tooBig"]) == (True, False)
    assert shapes.report_opt_in(mine["opt_in"], mine["report"])["collecting"] is False


def test_a_skill_with_a_problem_is_never_approved():
    row = {**sample.SKILLS["skills"][0], "state": "approved"}
    assert shapes.room_skill(row)["state"] == "approved"
    refused = {**row, "problem": "This skill isn't fully synced yet."}
    assert shapes.room_skill(refused)["state"] == "not_approved"


def test_a_long_skill_name_is_still_listed():
    row = {**sample.SKILLS["skills"][0], "name": "a" * 70, "problem": "A skill name is too long."}
    assert shapes.room_skill(row)["name"] == "a" * 70


def test_an_unreadable_who_on_a_warning_is_not_main():
    warning = {"kind": "overlap", "repo": sample.REPO}
    assert shapes.code_warning(warning, {})["who"] is None
    assert shapes.code_warning({**warning, "who": "?"}, {})["who"]["key"]


def test_an_unknown_share_reason_is_not_the_mildest_one():
    share = {**sample.SHARES["pending"][0], "why": "looks like a secret"}
    assert shapes.waiting_share(share)["why"] == "unknown"


@pytest.mark.parametrize(
    ("change", "allowed"),
    [
        ({}, None),
        ({"fingerprint": ...}, False),
        ({"voids": [{**sample.LOG["rows"][0]}]}, False),  # no `depends`
        ({"voids": [{**sample.LOG["rows"][0], "depends": 1}]}, False),
    ],
)
def test_a_preview_needs_the_fingerprint_and_each_depends(change, allowed):
    void = {**sample.LOG["rows"][0], "depends": True}
    raw = {**sample.PREVIEW, "allowed": None, "voids": [void], **change}
    raw = {key: value for key, value in raw.items() if value is not ...}
    assert shapes.action_preview(raw, {})["allowed"] is allowed
