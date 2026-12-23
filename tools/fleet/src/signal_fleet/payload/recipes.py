"""What happens to a file of Signal's folder or Claude's: one table, first match wins.

The names of the sign-ins and tokens come from each tool's own path constants (mail's
config/paths.py, calendar's paths.py, rcs's config/paths.py, the browser and jobhunt example
configs, audiohub's config/paths.py, rooms' identity/ and member_relay/, the daemons' state
files). A tool that adds such a file needs a row here.
"""

import functools
import re
from enum import Enum


class Action(Enum):
    """What the move does with a file."""

    SKIP = "skip"  # never sent: sealed to one PC, a live sign-in, or run state
    CONFIG = "config"  # live or kept aside, by place/configs.py
    KEEP = "keep"  # to from-old-pc/, never live
    MERGE_ENV = "merge-env"
    TRANSLATE = "translate"  # JSON with paths in it
    COPY = "copy"


_ROWS: dict[str, tuple[tuple[Action, tuple[str, ...]], ...]] = {
    "signal": (
        (Action.SKIP, (
            # sealed to one PC, or a live sign-in
            "tools/mail/.state/accounts/**",
            "tools/calendar/.state/token.bin",
            "tools/*/.state/cookies*",
            "tools/browser/.profile*/**",
            "tools/jobhunt/.state/accounts.json",
            "tools/rcs/.state/gmcli/session*.json*",
            "tools/audiohub/.cache/**",
            "tools/rooms/.state/**/identity*.json*",
            "tools/rooms/.state/**/recovery-codes/**",
            "tools/rooms/.state/**/member_relay_cert.json*",
            # this PC's run state
            "tools/jobhunt/.state/runner.json",
            "tools/fleet/.state/**",
            "tools/backup/.state/**",
            "tools/*/.state/**/daemon.json",
            "tools/*/.state/**/sidecar.json",
            "tools/*/.state/**/token",
            "tools/*/.state/**/local-key",
            "tools/console/.state/session-digests.json",
            "tools/console/.state/hub.json",
            "tools/trading-desk/.state/api.json",
            "tools/*/.state/*.lock",
            # chosen again
            "tools/sessions/.state/full-auto.json",
            "tools/scheduler/.state/commands.approved",
            "tools/console/.state/remote.json",
            "tools/console/.state/remote-devices.json",
        )),
        (Action.KEEP, (".setup/**", ".claude/settings.local.json")),
        (Action.MERGE_ENV, (".env",)),
        (Action.TRANSLATE, (
            "tools/sessions/.state/agents.json",
            "tools/sessions/.state/waits.json",
            "tools/rooms/.state/**/code_repos.json",
            "tools/rooms/.state/**/rooms.json",
            "tools/scheduler/.state/items.json",
        )),
        (Action.CONFIG, (
            "tools/*/*.toml",
            "tools/*/.state/*.toml",
            "tools/whiteboard/.state/calibration.json",
        )),
    ),
    "claude": (
        (Action.SKIP, (".credentials.json",)),
        (Action.KEEP, ("settings*.json", "plugins/**")),
    ),
}  # fmt: skip


@functools.cache
def _pattern(glob: str) -> re.Pattern[str]:
    """`*` is part of one name, `**/` any number of folders, a last `/**` everything inside."""
    text = re.escape(glob)
    text = text.replace(r"\*\*/", "(?:[^/]+/)*").replace(r"/\*\*", "/.+").replace(r"\*", "[^/]*")
    # Any case: on Windows a differently spelled name is the same file, and a skip must hold.
    return re.compile(text, re.IGNORECASE | re.DOTALL)


def action_for(part: str, rel: str) -> Action:
    """What to do with `rel` (with "/") of `part`; every other part is copied."""
    for action, globs in _ROWS.get(part, ()):
        if any(_pattern(glob).fullmatch(rel) for glob in globs):
            return action
    return Action.COPY
