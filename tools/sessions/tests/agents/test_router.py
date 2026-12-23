"""Tests for the router: the right adapter, the bare model, and nothing opened on a refusal."""

import json
import re
from pathlib import Path

import pytest
from support.fakes import FakeAdapter

from claude_sessions.agents import LaunchSpec, RoutingAdapter
from claude_sessions.agents.router import NOT_INSTALLED_WORDS
from claude_sessions.models import ModelRefused, Source


class _Recorder(FakeAdapter):
    """A FakeAdapter that keeps the specs it was asked to open."""

    def __init__(self) -> None:
        super().__init__()
        self.opened: list[LaunchSpec] = []

    def open(self, spec, decide, ask, log_call=None):
        self.opened.append(spec)
        return super().open(spec, decide, ask, log_call)


def _spec(model: str) -> LaunchSpec:
    return LaunchSpec(Path("."), model, "default", session_id="s1")


def _turn_on(settings: Path, *sources: str) -> None:
    table = dict.fromkeys(sources, True)
    settings.write_text(json.dumps({"version": 1, "sources": table}), encoding="utf-8")


def test_routes_by_prefix_with_bare_model(model_settings) -> None:
    _turn_on(model_settings, "local")
    claude, local = _Recorder(), _Recorder()
    router = RoutingAdapter({Source.CLAUDE: claude, Source.LOCAL: local})

    router.open(_spec("opus"), None, None)
    router.open(_spec("local/example:0.6b"), None, None)

    assert [spec.model for spec in claude.opened] == ["opus"]
    assert [spec.model for spec in local.opened] == ["example:0.6b"]


def test_refused_model_opens_nothing(model_settings) -> None:
    claude, local = _Recorder(), _Recorder()
    router = RoutingAdapter({Source.CLAUDE: claude, Source.LOCAL: local})

    with pytest.raises(ModelRefused, match="Local models are off"):
        router.open(_spec("local/example:0.6b"), None, None)

    assert claude.opened == local.opened == []


def test_uninstalled_source_in_words(model_settings) -> None:
    _turn_on(model_settings, "codex")
    router = RoutingAdapter({Source.CLAUDE: _Recorder()})

    words = re.escape(NOT_INSTALLED_WORDS[Source.CODEX])  # Windows has words of its own.
    with pytest.raises(ModelRefused, match=words):
        router.open(_spec("codex/gpt-6.2-sol"), None, None)
