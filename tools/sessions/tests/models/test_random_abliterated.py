"""Seeded sequences of everything that changes what an abliterated model may do."""

import dataclasses
import json
import random
from pathlib import Path

import pytest

from claude_sessions.agents.adapter import LaunchSpec, ToolCall
from claude_sessions.models import (
    Launch,
    ModelRefused,
    Source,
    check_launch,
    label,
    parse_ref,
    read_inputs,
)
from claude_sessions.models.abliterated import is_abliterated, needs_restart
from claude_sessions.models.abliterated.limits import limits_now
from claude_sessions.models.pins import Found, disguised, verify
from claude_sessions.roles import OTHER_LIMITS

SEQUENCES, STEPS = 300, 40
MODELS = ("example", "example-heretic", "other-abliterated")
JOBS = ("building", "reviewing", "planning", "design", None)
ROLES = ("main", "manager", "helper", "room_agent", "room_request")
ALLOWABLE = ("main", "manager", "building", "reviewing", "planning", "design")
WRITES = ("Edit", "Write", "Bash", "Grep", "mcp__sessions__start_session")


class World:
    """The settings file, the server's digests and the agents launched so far."""

    def __init__(self, path: Path, rng: random.Random) -> None:
        self.path, self.rng = path, rng
        self.table: dict = {"pins": {}, "write_roles": [], "rooms": False, "marked": []}
        self.digests = dict.fromkeys(MODELS, "d0")
        self.server = "ollama"
        self.is_corrupt = False
        # (spec, abliterated at launch)
        self.agents: list[tuple[LaunchSpec, bool]] = []
        self.save()

    def save(self) -> None:
        content = {"version": 1, "sources": {"local": True}, "abliterated": self.table}
        self.path.write_text("{" if self.is_corrupt else json.dumps(content))

    def locate(self, url: str, model: str) -> Found:
        if self.server == "gone":
            raise verify.CantCheck()
        return Found(self.server, "u", "gguf", digest=self.digests[model])

    def seen_as(self, url: str, model: str) -> tuple[set[str], set[str], str]:
        return set(), set(), "" if self.server == "gone" else self.digests[model]

    def change(self) -> None:
        rng, table = self.rng, self.table
        name = rng.choice(MODELS)
        ref = f"local/{name}"
        step = rng.choice(("mark", "pin", "unpin", "role", "rooms", "swap", "server", "corrupt"))
        if step == "mark":
            table["marked"] = rng.choice(([], [ref], [f"local/{m}" for m in MODELS]))
        elif step == "pin":
            table["pins"][ref] = {
                "server": "ollama",
                "uploader": "u",
                "format": "gguf",
                "digest": self.digests[name],
            }
        elif step == "unpin":
            table["pins"].pop(ref, None)
        elif step == "role":
            table["write_roles"] = rng.sample(ALLOWABLE, rng.randrange(len(ALLOWABLE)))
        elif step == "rooms":
            table["rooms"] = not table["rooms"]
        elif step == "swap":
            self.digests[name] = f"d{rng.randrange(3)}"
        elif step == "server":
            self.server = rng.choice(("ollama", "llama_cpp", "gone"))
        else:
            self.is_corrupt = not self.is_corrupt
        self.save()

    def is_marked(self, name: str) -> bool:
        return not self.is_corrupt and f"local/{name}" in self.table["marked"]

    def is_opted_in(self, role: str, job: str | None) -> bool:
        if self.is_corrupt or role.startswith("room"):
            return False
        wanted = job if role == "helper" else role
        return wanted is not None and wanted in self.table["write_roles"]


async def launch(world: World, tmp_path: Path) -> None:
    """One create, resume, restart or room run: the router's checks, then prepare()'s."""
    name, role, job = (world.rng.choice(c) for c in (MODELS, ROLES, JOBS))
    ref = parse_ref(f"local/{name}")
    inputs = read_inputs()
    abliterated = "heretic" in name or "abliterated" in name or world.is_marked(name)
    try:
        check_launch(Launch(ref, role), inputs)
        await verify.require_pinned(ref, inputs.choices)
    except ModelRefused:
        return
    assert inputs.choices.sources[Source.LOCAL]
    marked = inputs.choices.abliterated.marked
    assert is_abliterated(ref, marked) == abliterated
    if abliterated:
        pin = world.table["pins"][f"local/{name}"]
        assert (pin["server"], pin["digest"]) == (world.server, world.digests[name])
        assert label(ref, marked).endswith("Abliterated")
        assert not role.startswith("room") or world.table["rooms"]
    spec = LaunchSpec(tmp_path, name, "default", session_id="s", role=role)
    spec = dataclasses.replace(spec, job=job, is_abliterated=abliterated)
    world.agents.append((spec, abliterated))


def call_a_tool(world: World) -> None:
    """The gate's step 1, for a write call and a read call of one running agent."""
    spec, was = world.rng.choice(world.agents)
    tool = ToolCall(world.rng.choice(WRITES), {}, None)
    limits = limits_now(spec, OTHER_LIMITS)
    if was or world.is_marked(spec.model):
        if limits.is_allowed(tool.tool_name):
            assert world.is_opted_in(spec.role, spec.job), (spec, tool.tool_name, world.table)
        if spec.role.startswith("room") and (world.is_corrupt or not world.table["rooms"]):
            assert not limits.is_allowed("Read")
    # A live switch to or from such a model never happens.
    other = parse_ref(f"local/{world.rng.choice(MODELS)}")
    if was and spec.model == "example-heretic":
        assert needs_restart("local/example-heretic", other)


@pytest.mark.asyncio
async def test_random_sequences(model_settings: Path, tmp_path: Path, monkeypatch) -> None:
    for seed in range(SEQUENCES):
        verify._verified.clear()
        world = World(model_settings, random.Random(seed))
        monkeypatch.setattr(verify, "locate", world.locate)
        monkeypatch.setattr(disguised, "seen_as", world.seen_as)  # Else a real port is asked.
        for _ in range(STEPS):
            step = world.rng.random()
            if step < 0.45:
                world.change()
            elif step < 0.75:
                await launch(world, tmp_path)
            elif world.agents:
                call_a_tool(world)
