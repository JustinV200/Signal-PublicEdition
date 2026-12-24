"""Which models are abliterated, what they may call, and the rules and picks around them."""

import dataclasses
import json
from pathlib import Path

import pytest

from claude_sessions.agents.adapter import LaunchSpec, PrivateSpec, ToolCall
from claude_sessions.agents.tool_gate import ToolGate
from claude_sessions.models import (
    Launch,
    ModelChoices,
    ModelRefused,
    Ranking,
    RuleInputs,
    Source,
    check_launch,
    label,
    launch_model,
    load_choices,
    parse_ref,
)
from claude_sessions.models.abliterated import (
    HELPER_JOBS,
    HELPER_ROLE_NAMES,
    ROOM_ROLE_NAMES,
    AbliteratedSettings,
    Pin,
    PinnedFile,
    is_abliterated,
    parse_abliterated,
)
from claude_sessions.models.abliterated.limits import (
    READING_TOOLS,
    abliterated_limits,
    limits_now,
)
from claude_sessions.models.rules import NOT_PINNED_WORDS, ROOMS_OFF_WORDS
from claude_sessions.read_only import ListedCommands
from claude_sessions.roles import HELPER_ROLES, MAIN_LIMITS, OTHER_LIMITS, ROOM_ROLES

HERETIC = "local/example-heretic"
NORMAL = "local/example"
PIN = {"server": "ollama", "uploader": "someone", "format": "gguf", "digest": "d1"}
ON = {"claude": True, "local": True}


def write(path: Path, **table: object) -> None:
    path.write_text(json.dumps({"version": 1, "sources": ON, "abliterated": table}))


@pytest.mark.parametrize(
    "name", ["a-Abliterated", "b-UNCENSORED", "Heretic-9b", "example-20B-jail-broke", "xjailbroke"]
)
def test_name_match_cannot_be_unmarked(name) -> None:
    ref = parse_ref(f"local/{name}")

    assert is_abliterated(ref) and is_abliterated(ref, marked=())
    assert label(ref) == f"{name}, local, Abliterated"


def test_marks_add_names_with_no_such_word() -> None:
    ref = parse_ref(NORMAL)

    assert not is_abliterated(ref) and is_abliterated(ref, {NORMAL})
    assert label(ref, {NORMAL}).endswith("Abliterated")
    assert not is_abliterated(parse_ref("opus"), {"opus"})


def test_role_names_match_the_roles_package() -> None:
    assert ROOM_ROLE_NAMES == ROOM_ROLES
    assert HELPER_ROLE_NAMES == HELPER_ROLES


def test_own_tier_row_only() -> None:
    ranking = Ranking({"example-27b": 4})

    assert ranking.tier_of(parse_ref("local/example-27b")) == 4
    assert ranking.tier_of(parse_ref("local/example-27b-heretic")) is None


@pytest.mark.parametrize("role", [None, "main", "manager", "helper", "adopted"])
def test_read_only_set_has_no_grep_or_shell(role) -> None:
    base = MAIN_LIMITS if role == "main" else OTHER_LIMITS

    limits = abliterated_limits(base, role, "building", AbliteratedSettings())

    assert limits.allowed == READING_TOOLS == ("Read", "Glob", "AskUserQuestion")
    for tool in ("Grep", "Bash", "Edit", "Write", "Agent", "mcp__sessions__start_session", "New"):
        assert not limits.is_allowed_for(tool, is_subagent=False)
        assert not limits.is_allowed_for(tool, is_subagent=True)


def test_builder_opt_in_does_not_cover_reviewer() -> None:
    settings = AbliteratedSettings(write_roles=frozenset({"building"}))

    def may_edit(role, job):
        return abliterated_limits(OTHER_LIMITS, role, job, settings).is_allowed("Edit")

    assert may_edit("helper", "building")
    assert not any(may_edit("helper", job) for job in HELPER_JOBS if job != "building")
    for role, job in (("helper", None), ("helper", "other"), ("manager", "building")):
        assert not may_edit(role, job)
    # A reviewing helper launches under its own role name.
    settings = AbliteratedSettings(write_roles=frozenset({"reviewing"}))
    assert (
        abliterated_limits(OTHER_LIMITS, "helper_reviewer", "reviewing", settings) is OTHER_LIMITS
    )


def test_a_room_only_reads_and_only_when_rooms_are_on() -> None:
    every = frozenset(HELPER_JOBS) | {"main", "manager"}
    for rooms, expected in ((False, ()), (True, ("Read", "Glob"))):
        settings = AbliteratedSettings(write_roles=every, rooms=rooms)

        limits = abliterated_limits(OTHER_LIMITS, "room_agent", "building", settings)

        assert limits.allowed[:2] == expected


@pytest.mark.asyncio
async def test_opt_out_stops_the_next_edit(model_settings: Path, tmp_path: Path) -> None:
    async def yes(call):
        return True

    spec = LaunchSpec(tmp_path, "example-heretic", "default", session_id="s", role="helper")
    spec = dataclasses.replace(spec, job="building", is_abliterated=True)
    gate = ToolGate(spec, OTHER_LIMITS, yes, None)
    edit = ToolCall("Edit", {}, None)

    write(model_settings, write_roles=["building"])
    assert await gate.allows(edit, ())
    write(model_settings, write_roles=[])
    assert not await gate.allows(edit, ())
    write(model_settings, write_roles=["building"])
    model_settings.write_text("not json")
    assert not await gate.allows(edit, ())


@pytest.mark.asyncio
async def test_a_cut_model_gets_no_read_only_commands(model_settings: Path, tmp_path: Path) -> None:
    async def no(call):
        return False

    write(model_settings)
    spec = LaunchSpec(tmp_path, "example", "default", session_id="s", role="manager")
    private = PrivateSpec((), tmp_path)
    for changed in ({}, {"private": private}):
        cut = dataclasses.replace(spec, is_abliterated=True, **changed)
        gate = ToolGate(cut, OTHER_LIMITS, no, None, None, ListedCommands())
        assert not await gate.allows(ToolCall("Bash", {"command": "pwd"}, None), ())


def test_a_mark_made_later_reaches_a_running_agent(model_settings: Path, tmp_path: Path) -> None:
    spec = LaunchSpec(tmp_path, "example", "default", session_id="s", role="manager")

    write(model_settings)
    assert limits_now(spec, OTHER_LIMITS) is OTHER_LIMITS
    write(model_settings, marked=[NORMAL])
    assert not limits_now(spec, OTHER_LIMITS).is_allowed("Bash")


@pytest.mark.parametrize("table", [[], {"marked": "local/x"}, {"marked": [NORMAL, 3]}])
def test_a_broken_table_turns_local_off(model_settings: Path, table) -> None:
    model_settings.write_text(json.dumps({"version": 1, "sources": ON, "abliterated": table}))

    choices = load_choices()

    assert not choices.sources[Source.LOCAL] and choices.sources[Source.CLAUDE]
    assert choices.abliterated.pins == {}


def test_doubtful_pins_are_left_out() -> None:
    file = {"path": "a/b.gguf", "size": 4, "mtime_ns": 1, "sha256": "a" * 64}
    lms = {"server": "lm_studio", "uploader": "u", "format": "gguf", "files": [file]}
    good = {HERETIC: PIN, "local/b-heretic": lms}
    bad = [
        PIN | {"digest": ""},
        PIN | {"uploader": " "},
        PIN | {"format": "pickle"},
        PIN | {"server": "vllm"},
        lms | {"files": []},
        lms | {"files": [file | {"sha256": "short"}]},
    ]
    entries = good | {f"local/bad{n}-heretic": pin for n, pin in enumerate(bad)}

    settings = parse_abliterated({"pins": entries, "rooms": "yes", "write_roles": "building"})

    assert set(settings.pins) == set(good)
    assert not settings.rooms and settings.write_roles == frozenset()


def _inputs(**table) -> RuleInputs:
    choices = ModelChoices(
        sources=dict.fromkeys(Source, True), abliterated=AbliteratedSettings(**table)
    )
    return RuleInputs(choices, Ranking({}), None)


def test_launch_needs_a_pin_and_rooms_their_switch() -> None:
    pin = Pin("lm_studio", "u", "gguf", files=(PinnedFile("a.gguf", 4, 1, "a" * 64),))
    ref = parse_ref(HERETIC)

    with pytest.raises(ModelRefused, match="isn't pinned"):
        check_launch(Launch(ref, "manager"), _inputs())
    assert str(ModelRefused(NOT_PINNED_WORDS)) == NOT_PINNED_WORDS
    check_launch(Launch(ref, "manager"), _inputs(pins={HERETIC: pin}))
    for role in ROOM_ROLES:
        with pytest.raises(ModelRefused) as refusal:
            check_launch(Launch(ref, role), _inputs(pins={HERETIC: pin}))
        assert str(refusal.value) == ROOMS_OFF_WORDS
        check_launch(Launch(ref, role), _inputs(pins={HERETIC: pin}, rooms=True))


@pytest.mark.parametrize(
    ("role", "job", "allowed", "is_swapped"),
    [
        ("helper", "planning", [], True),
        ("helper", "reviewing", [], True),
        ("helper", "design", [], True),
        ("helper", "building", [], False),
        ("helper", "building", ["building"], True),
        ("helper", None, ["building"], False),
        ("main", None, [], False),
        ("main", None, ["main"], True),
        ("manager", None, ["building"], False),
        ("manager", None, ["manager"], True),
        ("room_agent", None, ["building"], False),
    ],
)
def test_toggle_swaps_new_agents_only(model_settings, role, job, allowed, is_swapped) -> None:
    pin = PIN | {"normal": NORMAL}
    table = {"pins": {HERETIC: pin}, "variant": {NORMAL: HERETIC}, "write_roles": allowed}
    write(model_settings, **table)

    got = launch_model(NORMAL, role == "manager", role=role, job=job)

    assert got.model == (HERETIC if is_swapped else NORMAL)
    assert ("Abliterated version" if is_swapped else "Normal version") in got.note


def test_no_swap_without_a_pin_that_names_the_pair(model_settings: Path) -> None:
    write(model_settings, pins={HERETIC: PIN}, variant={NORMAL: HERETIC}, write_roles=["manager"])

    got = launch_model(NORMAL, True)

    assert got.model == NORMAL and "isn't pinned" in got.note
    assert launch_model("sonnet", True).note is None
