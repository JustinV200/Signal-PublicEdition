"""Spaces and letter case around a source prefix: one source at every layer, or refused."""

import random
from pathlib import Path

import pytest
from support.fakes import FakeAdapter

from claude_sessions.agents import LaunchSpec, RoutingAdapter
from claude_sessions.daemon.session import SessionError, refuse_unlaunchable
from claude_sessions.daemon.usage_guard.enforce import _adapter_for
from claude_sessions.models import (
    ModelRefused,
    Source,
    cap_for_launch,
    launch_model,
    parse_ref,
    source_of,
)
from claude_sessions.models.ref import NAME_CHARS

PREFIXES = ("", "claude", "codex", "local", "claude/local", "claude/codex", "claude/claude")
SPACES = ("", "", " ", "  ", "\t", "\n")
# Seen by nobody or taken for another character; none of these is a space to strip().
UNSEEN = ("\u200b", "\ufeff", "\u2060", "\u00ad", "\u202e", "\0", "\uff0f", "\u217c")


def _typed(rng: random.Random, prefix: str) -> str:
    """ "<prefix>/model:1" with random spaces around each part and random prefix case."""
    words = prefix.split("/") if prefix else []
    parts = ["".join(rng.choice((c, c.upper())) for c in word) for word in words]
    around = SPACES * 6 + UNSEEN  # Mostly spaces, so most strings are good ones.
    return "/".join(f"{rng.choice(around)}{p}{rng.choice(around)}" for p in [*parts, "model:1"])


@pytest.mark.asyncio
async def test_every_layer_reads_the_same_source(model_settings: Path) -> None:
    model_settings.write_text(
        '{"version": 1, "sources": {"codex": true, "local": true}}', encoding="utf-8"
    )
    adapters = {source: FakeAdapter() for source in Source}
    router = RoutingAdapter(adapters)
    for seed in range(300):
        rng = random.Random(seed)
        prefix = rng.choice(PREFIXES)
        text = _typed(rng, prefix)
        note = f"seed {seed}: {text!r}"
        # A prefix behind claude/ would be stored as another source's.
        if "/" in prefix or any(char in text for char in UNSEEN):
            with pytest.raises(ModelRefused):
                parse_ref(text)
            with pytest.raises(ModelRefused):
                launch_model(text, False)
            continue
        source = Source(prefix or "claude")
        stored = "model:1" if source is Source.CLAUDE else f"{source}/model:1"
        assert source_of(text) is source, note
        assert parse_ref(text).stored == stored, note
        assert launch_model(text, False).model == stored, note  # What the record keeps.
        assert _adapter_for(router, text) is adapters[source], note  # The usage guard's.
        opened = len(adapters[source].sessions)
        router.open(LaunchSpec(Path(), text, "default"), None, None)
        assert len(adapters[source].sessions) == opened + 1, note


@pytest.mark.asyncio
async def test_a_name_outside_the_allow_list_is_refused_on_every_way_in(
    model_settings: Path,
) -> None:
    model_settings.write_text(
        '{"version": 1, "sources": {"codex": true, "local": true}}', encoding="utf-8"
    )
    router = RoutingAdapter({source: FakeAdapter() for source in Source})
    allowed = "abcXYZ019._-:/@+[]"
    for seed in range(400):
        rng = random.Random(seed)
        bad = " "
        while bad.isspace() or NAME_CHARS.fullmatch(bad):
            bad = chr(rng.choice((rng.randrange(0x3000), rng.randrange(0xE000, 0x11000))))
        name = [rng.choice(allowed) for _ in range(rng.randrange(8))]
        name.insert(rng.randrange(len(name) + 1), bad)
        text = rng.choice(("", "local/", "codex/", "claude/")) + "".join(name)
        note = f"seed {seed}: {text!r}"
        for way_in in (parse_ref, cap_for_launch, lambda t: launch_model(t, True)):
            with pytest.raises(ModelRefused):
                way_in(text)
        for way_in in (_adapter_for, refuse_unlaunchable):
            with pytest.raises(SessionError):
                way_in(router, text)
        with pytest.raises(ModelRefused):
            router.open(LaunchSpec(Path(), text, "default"), None, None)
        assert not any(router.adapter_for(parse_ref(f"{s}/m")).sessions for s in Source), note
