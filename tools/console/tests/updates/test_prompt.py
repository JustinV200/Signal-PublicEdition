"""The Hand to Claude prompt's reset point."""

from signal_console.updates.prompt import build_prompt


def test_prompt_resets_to_the_current_head_not_the_older_pre_update_sha() -> None:
    # After an aborted update HEAD is the commit of local edits; the pre-update sha is older.
    state = {"conflicts": ["tools/mail/config.toml"], "pre_update_sha": "a" * 40}
    prompt = build_prompt(state, "b" * 40)
    assert f"git reset --keep {'b' * 40}" in prompt
    assert "a" * 40 not in prompt
