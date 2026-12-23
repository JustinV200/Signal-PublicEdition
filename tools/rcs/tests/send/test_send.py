"""P2-T1 tests for texting other people: the security table, off-by-default, and behaviour.

The security table (and the off-by-default rows) is exempt from the test count
(codingrules.md section 8). Option (b)'s agent-line rows don't apply: rcs runs
option (a), the self-chat. Sends go only to the fake gmcli.
"""

import contextlib
import dataclasses
import json
from dataclasses import dataclass

import pytest
from mcp import Client
from signal_brief import BriefPaths, current_entries, local_now
from support.archive import FakeArchive
from support.fakes import (
    OWN_NUMBERS,
    FakeGmcli,
    fake_config,
    make_brief_paths,
    make_paths,
    set_owner_channel,
)

from rcs_tool.config import RcsConfig, SendSettings, StatePaths
from rcs_tool.engine import Engine
from rcs_tool.mcp_server import build_server
from rcs_tool.send import BAD_CONFIG, DISABLED, PeopleSender, SendRefused

NOW = local_now()
NOW_MS = int(NOW.timestamp() * 1000)
CHANNEL = "1"
ECHO = {"stdout": {"conversation_id": "x", "message_id": "m-echo", "sent": True, "tmp_id": "t"}}
SELF = {"id": "p-me", "name": "", "e164": OWN_NUMBERS[0], "is_me": False}
OTHER_SIM = {"id": "p-sim", "name": "Me", "e164": OWN_NUMBERS[1], "is_me": True}
SAM = {"id": "p-sam", "name": "Sam Rivera", "e164": "+15555550123", "is_me": False}
STRANGER = {"id": "p-x", "name": "", "e164": "+15555550199", "is_me": False}
ALEX_KIM = {"id": "p-ak", "name": "Alex Kim", "e164": "+15555550121", "is_me": False}
ALEX_MOORE = {"id": "p-am", "name": "Alex Moore", "e164": "+15555550122", "is_me": False}
PAT = {"id": "p-pat", "name": "Pat Lee", "e164": "+15555550130", "is_me": False}
DAN = {"id": "p-dan", "name": "Dan Lee", "e164": "+15555550151", "is_me": False}
DANIEL = {"id": "p-dl", "name": "Daniel Ortiz", "e164": "+15555550152", "is_me": False}
JORDAN = {"id": "p-jo", "name": "Jordan Smith", "e164": "+15555550153", "is_me": False}
ZOE = {"id": "p-zoe", "name": "Zoë Park", "e164": "+15555550154", "is_me": False}
# Six contacts one short name matches, for the "and N more" cap.
CHRISES = [
    {"id": f"p-c{n}", "name": f"Chris {n}", "e164": f"+1555555016{n}", "is_me": False}
    for n in range(6)
]
ON = SendSettings(enabled=True)


@dataclass
class Env:
    gmcli: FakeGmcli
    paths: StatePaths
    brief_paths: BriefPaths
    config: RcsConfig


@pytest.fixture
def env(monkeypatch, tmp_path) -> Env:
    """A store with every kind of conversation the checks tell apart."""
    paths, brief_paths = make_paths(tmp_path), make_brief_paths(tmp_path)
    capture = [str(paths.sent_ids), str(tmp_path / "ledger-at-send.jsonl")]
    gmcli = FakeGmcli(monkeypatch, tmp_path, {"send text": {**ECHO, "capture": capture}})
    archive = FakeArchive(paths.database)
    for person in (SAM, ALEX_KIM, ALEX_MOORE, PAT, DAN, DANIEL, JORDAN, ZOE, *CHRISES):
        archive.contact(person["id"], person["name"], contact_id=f"c-{person['id']}")
    archive.conversation(CHANNEL, [SELF])  # the owner channel
    archive.conversation("2", [SELF, OTHER_SIM])  # another chat with only their numbers
    archive.conversation("3", [SAM, OTHER_SIM])  # saved contact 1:1
    archive.conversation("4", [STRANGER, SELF])  # stranger 1:1
    archive.conversation("5", [SAM, PAT, SELF], group=True)  # group the owner posted in
    archive.conversation("6", [ALEX_KIM, ALEX_MOORE, SELF], group=True)  # never posted in
    for conversation_id, person in (("8", DAN), ("9", DANIEL), ("10", JORDAN), ("11", ZOE)):
        archive.conversation(conversation_id, [person, SELF])
    archive.conversation("12", [*CHRISES, SELF], group=True)  # no 1:1 with any of them
    archive.message("m-1", "5", "p-me", body="hi all", timestamp_ms=NOW_MS, is_from_me=True)
    archive.message("m-2", "6", "p-ak", body="hey", timestamp_ms=NOW_MS)
    set_owner_channel(paths, CHANNEL)
    config = dataclasses.replace(fake_config(), send=ON)
    return Env(gmcli, paths, brief_paths, config)


def _write_config(paths: StatePaths, send: SendSettings) -> None:
    """rcs.toml as PeopleSender reads it on each send: the owner's numbers and [send]."""
    numbers = ", ".join(f'"{n}"' for n in OWN_NUMBERS)
    paths.config.write_text(
        f"[owner]\nnumbers = [{numbers}]\n[send]\n"
        f"enabled = {str(send.enabled).lower()}\nconfirm = {str(send.confirm).lower()}\n"
        f"max_per_hour = {send.max_per_hour}\n"
        f"max_per_conversation_per_hour = {send.max_per_conversation_per_hour}\n",
        encoding="utf-8",
    )


def _sender(env: Env, send: SendSettings = ON, ask=None) -> PeopleSender:
    _write_config(env.paths, send)
    extra = {"ask": ask} if ask else {}
    return PeopleSender(Engine(env.config.engine, env.paths), env.paths, env.brief_paths, **extra)


def _sent_to(env: Env) -> list[str]:
    """The --to= conversation of every send the fake gmcli got."""
    return [
        arg.removeprefix("--to=")
        for argv in env.gmcli.calls()
        for arg in argv
        if arg.startswith("--to=")
    ]


def _call(sender: PeopleSender, tool: str, target: str, text: str = "see you at 6") -> str:
    method = sender.send if tool == "send" else sender.send_new
    return method(target, text, NOW)


# `outcome` is the conversation the text reaches, or a word from the refusal.
@pytest.mark.parametrize(
    ("tool", "target", "outcome"),
    [
        ("send", CHANNEL, "that's the owner"),  # the owner channel
        ("send", "2", "that's the owner"),  # only the owner's own numbers
        ("new", OWN_NUMBERS[0], "that's the owner"),  # their own number
        ("new", "(555) 555-0101", "that's the owner"),  # their other number, without +1
        ("send", "4", "saved contact 1:1"),  # stranger 1:1
        ("send", "6", "saved contact 1:1"),  # group the owner never posted in
        ("send", "999", "no conversation with that id"),  # not in the store
        ("send", "3", "3"),  # saved-contact 1:1
        ("send", "5", "5"),  # group the owner posted in
        ("new", "sam rivera", "3"),  # saved contact by name
        ("new", "555-555-0123", "3"),  # saved contact by number
        ("new", "+15555550177", "isn't one of the owner's saved contacts"),  # unknown number
        ("new", "Alex", "more than one saved contact"),  # ambiguous name
        ("new", "Al", "at least 3 letters"),  # too short to pick a person
        ("new", "d l", "at least 3 letters"),  # spaces don't count toward the 3
        ("new", "dá", "at least 3 letters"),  # nor do combining accents ("dá")
        ("new", "d́ l", "at least 3 letters"),
        ("new", "Pat Lee", "start one from the phone"),  # saved, but no 1:1 to send in
        ("new", "dan lee", "8"),  # exact full name, though "Dan" starts Daniel too
        ("new", "Danie", "9"),  # word prefix
        ("new", "smi", "10"),  # prefix of a later word
        ("new", "jordan", "10"),  # "Dan" never matches Jordan (ambiguous test below)
        ("new", "rdan", "isn't one of the owner's saved contacts"),  # bare substrings don't match
        ("new", "zoe park", "11"),  # accent-folded
    ],
)
def test_security_table(env, tool, target, outcome) -> None:
    sender = _sender(env)
    if outcome.isdigit():
        assert _call(sender, tool, target) == "Sent."
        assert _sent_to(env) == [outcome]
    else:
        with pytest.raises(SendRefused, match=outcome):
            _call(sender, tool, target)
        assert _sent_to(env) == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("tool", "arguments"),
    [("rcs_send", {"conversation_id": "3"}), ("rcs_send_new", {"recipient": "Sam Rivera"})],
)
@pytest.mark.parametrize(
    ("is_on_at_start", "file_text", "message"),
    [
        (False, None, DISABLED),  # no rcs.toml: the default is off
        (True, None, DISABLED),  # no rcs.toml, whatever the server started with
        (True, "[send]\nenabled = false\n", DISABLED),  # on at start, then switched off
        (True, "[send]\nenabled = 'yes'\n", BAD_CONFIG),  # unreadable [send]
    ],
)
async def test_disabled_by_default_refuses_everything(
    env, tool, arguments, is_on_at_start, file_text, message
) -> None:
    if file_text is not None:
        env.paths.config.write_text(file_text, encoding="utf-8")
    start_config = env.config if is_on_at_start else fake_config()
    server = build_server(start_config, env.paths, env.brief_paths)
    async with Client(server) as client:
        result = await client.call_tool(tool, {**arguments, "text": "hi"})

    assert result.is_error
    assert "".join(block.text for block in result.content).endswith(message)
    assert env.gmcli.calls() == []
    assert not env.paths.sent_ids.exists()
    assert not env.paths.sends.exists()
    assert current_entries(env.brief_paths) == []


@pytest.mark.parametrize(
    ("query", "listed", "more"),
    [
        ("Dan", ['"8"', '"9"'], ""),  # Dan Lee and Daniel Ortiz, never Jordan Smith
        ("Chris", ["null"] * 5, "and 1 more"),  # capped at 5, none with a 1:1 yet
    ],
)
def test_ambiguous_name_lists_conversation_ids_and_logs_only_the_code(
    env, query, listed, more
) -> None:
    with pytest.raises(SendRefused, match="more than one saved contact") as refusal:
        _sender(env).send_new(query, "hi", NOW)

    message = str(refusal.value)
    assert message.count('"conversation_id"') == len(listed)
    assert all(conversation_id in message for conversation_id in listed)
    assert "Jordan" not in message and "+1555" not in message and "55555" not in message
    assert message.endswith(more)
    [record] = [json.loads(line) for line in env.paths.sends.read_text().splitlines()]
    assert (record["to"], record["reason"]) == ("an unknown recipient", "AMBIGUOUS")


@pytest.mark.parametrize(
    ("caps", "targets", "expected"),
    [
        ((2, 5), ["3", "5", "3"], ["3", "5"]),  # overall cap
        ((20, 1), ["3", "3", "5"], ["3", "5"]),  # per-conversation cap
    ],
)
def test_caps(env, caps, targets, expected) -> None:
    sender = _sender(env, SendSettings(True, False, *caps))
    for target in targets:
        try:
            sender.send(target, "hi", NOW)
        except SendRefused as refusal:
            assert "hourly limit" in str(refusal)
    assert _sent_to(env) == expected


def test_ledger_pending_is_written_before_the_send(env, tmp_path) -> None:
    _sender(env).send("3", "secret plan", NOW)

    at_send = [
        json.loads(line) for line in (tmp_path / "ledger-at-send.jsonl").read_text().splitlines()
    ]
    assert [(r["event"], r["kind"], r["conversation_id"]) for r in at_send] == [
        ("pending", "send", "3")
    ]
    ledger = env.paths.sent_ids.read_text()
    assert "secret plan" not in ledger
    assert '"message_id": "m-echo"' in ledger


@pytest.mark.parametrize(
    ("target", "who", "title"),
    [
        (
            "4",
            "an unknown number ending 0199",
            "Didn't text an unknown number ending 0199 (refused)",
        ),
        ("5", "a group chat with Sam Rivera", "Texted a group chat with Sam Rivera"),
    ],
)
def test_log_and_brief_record_masked_recipient_and_capped_copy(env, target, who, title) -> None:
    text = "line one\n" + "x" * 1500
    with contextlib.suppress(SendRefused):
        _sender(env).send(target, text, NOW)

    [record] = [
        json.loads(line) for line in env.paths.sends.read_text(encoding="utf-8").splitlines()
    ]
    assert record["to"] == who
    assert len(record["text"]) == 600 and record["text"].startswith("line one x")
    [entry] = current_entries(env.brief_paths)
    assert entry.content.title == title
    assert entry.content.kind == "done" and entry.content.untrusted
    assert entry.content.detail == record["text"]


def test_confirm_refuses_when_the_dialog_says_deny(env) -> None:
    asked = []

    def deny(title, message, *, timeout_s):
        asked.append(message)
        return False

    with pytest.raises(SendRefused, match="Allow"):
        _sender(env, SendSettings(enabled=True, confirm=True), ask=deny).send("3", "hi", NOW)

    assert "To: Sam Rivera" in asked[0]
    assert _sent_to(env) == []
    assert '"event": "failed"' in env.paths.sent_ids.read_text()
