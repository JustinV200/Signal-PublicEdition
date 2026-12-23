"""The implementer model a manager is told: the setting, until Style or an Advanced pick."""

import json

import pytest

from claude_sessions.roles import role_prompt


@pytest.mark.parametrize(
    ("settings", "expected"),
    [
        ({}, "opus"),
        ({"style": "saver"}, "sonnet"),
        ({"roles": {"building": "haiku"}}, "haiku"),
        # A subagent takes a Claude alias only, so another source's pick keeps the setting.
        ({"sources": {"local": True}, "roles": {"building": "local/example"}}, "opus"),
    ],
)
def test_implementer_model_follows_style_and_advanced(
    model_files, model_settings, settings, expected
) -> None:
    model_files[0].write_text('[models]\nimplementer = "opus"\n')
    model_settings.write_text(json.dumps({"version": 1, **settings}))

    assert f'implementer subagents get model "{expected}"' in role_prompt("manager", "s-1")
