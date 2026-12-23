"""Which of the daemon's variables a room session's CLI never sees."""

import pytest

from claude_sessions.agents.claude.rooms import room_env


@pytest.mark.parametrize(
    ("name", "is_blanked"),
    [
        ("GH_TOKEN", True),
        ("AWS_SECRET_ACCESS_KEY", True),
        ("AWS_ACCESS_KEY_ID", True),
        ("CLAUDE_CODE_OAUTH_REFRESH_TOKEN", True),
        ("CLAUDE_CODE_MESSAGING_TOKEN", True),
        ("OPENAI_APIKEY", True),
        ("PGPASSWORD", True),
        ("MYSQL_PWD", True),
        ("AZURE_DEVOPS_EXT_PAT", True),
        ("GOOGLE_APPLICATION_CREDENTIALS", True),
        ("DATABASE_URL", True),
        ("spotify_client_secret", True),
        # The CLI's own sign-in; the scrub switch keeps it from the commands it runs.
        ("CLAUDE_CODE_OAUTH_TOKEN", False),
        ("ANTHROPIC_API_KEY", False),
        ("CLAUDE_CODE_SKIP_BEDROCK_AUTH", False),
        ("CLAUDE_CODE_API_KEY_HELPER_TTL_MS", False),
        # Not credentials, and the CLI or its shell needs some of them.
        ("PATH", False),
        ("PWD", False),
        ("CLAUDE_CODE_MAX_OUTPUT_TOKENS", False),
        ("KEYBOARD_LAYOUT", False),
        ("CLAUDE_CONFIG_DIR", False),
    ],
)
def test_credentials_are_blanked_and_the_sign_in_kept(name: str, is_blanked: bool) -> None:
    env = room_env({name: "value"})
    assert (env.get(name) == "") is is_blanked and "value" not in env.values()
    assert env["CLAUDE_CODE_SUBPROCESS_ENV_SCRUB"] == "1"
