"""Which switches each tool has, and its Show tab default (spec 7.5's table).

Active lives in setup's state (`setup active`, which enforces it); only Show tab and
the touched flag live in the console. Every switchable setup tool has a row here: a
drift test checks the rows against setup's `tools.json` (rows for tools that aren't
registered yet, such as rooms and fleet, are allowed). console, setup, publish and
phone-app have no switches and no row.
"""

# Tool -> Show tab default; None means the tool has no Show tab (it has no designed page).
# Active defaults to on for every tool once it's set up, so it needs no column.
SHOW_TAB_DEFAULTS: dict[str, bool | None] = {
    "mail": True,
    "calendar": True,
    "rooms": True,
    "trading-desk": True,
    "analysis-chamber": True,
    "scheduler": True,
    "jobhunt": True,
    "audiohub": True,
    "whiteboard": True,
    # The spec turns it on once two or more devices are linked; until the console can tell, off.
    "fleet": False,
    "browser": False,
    "rcs": False,
    "sleepmode": False,
    "keyforge": False,
    "brief": False,
    "mail-digest": False,
    "sessions": False,
    "usage": False,
    "vault": False,
    "contextmeter": None,
    "agentguard": None,
    # Not in spec 7.5's table; none has a page, so they get Active only.
    "agents": None,
    "backup": None,
    "copytone": None,
}

# Always on (D4): its daemon runs main and every manager, so it has only Show tab.
NO_ACTIVE_SWITCH = frozenset({"sessions"})


def has_active_switch(tool: str) -> bool:
    """True when the tool is in the table and Active can be switched for it."""
    return tool in SHOW_TAB_DEFAULTS and tool not in NO_ACTIVE_SWITCH


def has_show_tab_switch(tool: str) -> bool:
    """True when the tool is in the table and has a Show tab (a page)."""
    return SHOW_TAB_DEFAULTS.get(tool) is not None
