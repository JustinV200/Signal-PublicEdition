"""room_env: a room session's environment, without the credentials the daemon was started with.

The SDK starts the CLI with the daemon's whole environment, and a shell the CLI runs inherits
it, so a room member could have the agent print a token from it. The SDK can only add or
replace a variable, not remove one, so credential-like names are set to "" instead.
"""

import re
from collections.abc import Mapping

# Words that mark a variable as a credential, as a whole part of its name: GH_TOKEN and
# AWS_ACCESS_KEY_ID match, MAX_OUTPUT_TOKENS, KEYBOARD and PWD don't.
_CREDENTIAL_NAME = re.compile(
    r"(TOKEN|SECRETS?|PASSWORD|PASSWD|PASSPHRASE|CREDENTIALS?|CREDS|API_?KEY|DATABASE_URL"
    r"|WEBHOOK|CONN(ECTION)?_?STR(ING)?|(?<![A-Z0-9])(KEY|PAT|AUTH|COOKIE)|_(PASS|PWD))"
    r"(?![A-Z])",
    re.IGNORECASE,
)
# What the CLI may be signed in with. SCRUB below keeps these from the commands it runs.
_SIGN_IN_NAMES = frozenset(
    {
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_AWS_API_KEY",
        "ANTHROPIC_FOUNDRY_API_KEY",
        "ANTHROPIC_FOUNDRY_AUTH_TOKEN",
        "AWS_BEARER_TOKEN_BEDROCK",
        "CLAUDE_CODE_OAUTH_TOKEN",
    }
)
# Names that look like credentials but only say how the CLI signs in.
_SIGN_IN_SWITCHES = re.compile(r"CLAUDE_CODE_(SKIP_\w+_AUTH|(API_KEY|PROXY_AUTH)_HELPER_TTL_MS)")
_ROOM_ENV = {
    # The CLI adds the owner's private auto memory for the folder's git repo to every session,
    # whatever setting_sources says. A room agent's answers go to other people, and their text
    # mustn't steer writes to that memory.
    "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
    # The CLI strips its own sign-in (and other credentials it knows) from what it starts.
    "CLAUDE_CODE_SUBPROCESS_ENV_SCRUB": "1",
    # A run is one turn: nothing may go on in the background, and there is no later.
    "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1",
}


def room_env(environ: Mapping[str, str]) -> dict[str, str]:
    """The variables to set for a room session's CLI.

    Args:
        environ: The daemon's own environment, which the CLI inherits.

    Returns:
        "" for each credential-like name in environ except the CLI's sign-in, plus the
        switches every room session runs with.
    """
    blanked = {
        name: ""
        for name in environ
        if _CREDENTIAL_NAME.search(name)
        and name.upper() not in _SIGN_IN_NAMES
        and not _SIGN_IN_SWITCHES.fullmatch(name.upper())
    }
    return blanked | _ROOM_ENV
