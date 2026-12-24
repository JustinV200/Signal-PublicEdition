"""role_prompt with a named manager's instructions: after the role text, exactly as typed."""

from claude_sessions.roles.prompts import OWNER_SET_UP_TEXT, role_prompt


def test_the_owners_words_come_last_and_keep_their_braces() -> None:
    words = "Use {agent_id}, {helpers} and {}."
    plain = role_prompt("manager", "s-1")
    assert role_prompt("manager", "s-1", words) == plain + OWNER_SET_UP_TEXT + words
    assert role_prompt("manager", "s-1", "").endswith(OWNER_SET_UP_TEXT)
    assert role_prompt("main", "s-1", words) == role_prompt("main", "s-1")
