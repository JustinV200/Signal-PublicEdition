"""ThrottledMode: while it is on, only a few agents work at once and the others wait in line.

One switch for the whole daemon, off by default, with the number of agents as its
setting. Sessions report every state change (follow) and ask before a turn starts
(may_start); one that may not start joins the line (hold) and is started when a
running turn ends, first come first served. A running turn is never stopped, so just
after it is turned on more agents may work until theirs end. Both are saved, so a
daemon restart keeps them.
"""

import json
import logging
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

DEFAULT_AGENTS = 2
MAX_AGENTS = 100
ON_KEY, AGENTS_KEY = "on", "agents"
# The bus event that the mode changed (no agent) or that an agent now waits. It carries no
# fields: whoever shows them reads the `throttled_mode` and `tree` ops again.
THROTTLED_MODE_EVENT = "throttled_mode"


class ThrottledMode:
    """The switch and its setting, the agents whose turns run, and the line of those waiting."""

    def __init__(self, path: Path | None = None) -> None:
        """Load the saved switch and setting; a missing or unreadable file means off.

        Args:
            path: The state file (config.throttled_mode_file), or None to keep it in memory
                (tests).
        """
        self._path = path
        self._is_on, self._agents = _load(path) if path is not None else (False, DEFAULT_AGENTS)
        self._working: set[str] = set()
        # Agent id -> what starts its next turn, in the order they came.
        self._line: dict[str, Callable[[], None]] = {}
        self._is_closed = False

    def view(self) -> dict[str, Any]:
        """Whether it is on, its setting, how many agents work now and how many wait."""
        return {
            ON_KEY: self._is_on,
            AGENTS_KEY: self._agents,
            "working": len(self._working),
            "waiting": len(self._line),
        }

    def set(self, is_on: bool | None = None, agents: int | None = None) -> None:
        """Change and save the switch, the setting or both, then start whoever may now.

        Args:
            is_on: On or off; None leaves it.
            agents: How many may work at once while it is on, 1 to MAX_AGENTS; None leaves it.

        Raises:
            OSError: The file couldn't be written; nothing is changed.
        """
        is_on = self._is_on if is_on is None else is_on
        agents = self._agents if agents is None else agents
        if self._path is not None:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temp_path = self._path.with_name(self._path.name + ".tmp")
            temp_path.write_text(json.dumps({ON_KEY: is_on, AGENTS_KEY: agents}), encoding="utf-8")
            os.replace(temp_path, self._path)
        self._is_on, self._agents = is_on, agents
        logger.info("Throttled mode is %s, agents at once: %d", "on" if is_on else "off", agents)
        self._start_next()

    def may_start(self) -> bool:
        """Whether a turn may start now: a place is free and nobody is ahead in the line."""
        return self._has_place() and not self._line

    def hold(self, agent_id: str, start: Callable[[], None]) -> None:
        """Put an agent in the line (it keeps its place if it is in it) and start it once it may.

        Args:
            agent_id: The agent.
            start: Starts its next turn; called once, with its place already taken. It must
                lead to a follow() call, which gives the place back if no turn started.
        """
        if self._is_closed:
            return
        self._line.setdefault(agent_id, start)
        self._start_next()

    def follow(self, agent_id: str, is_working: bool, can_wait: bool) -> None:
        """Take in an agent's new state.

        Args:
            agent_id: The agent.
            is_working: Its turn runs. One that waits for the owner's answer doesn't count.
            can_wait: It could still start a turn; False takes it out of the line.
        """
        if is_working:
            self._working.add(agent_id)
        else:
            self._working.discard(agent_id)
        if not can_wait:
            self._line.pop(agent_id, None)
        self._start_next()

    def close(self) -> None:
        """Start nothing any more: the daemon is stopping its agents."""
        self._is_closed = True
        self._line.clear()

    def _has_place(self) -> bool:
        return not self._is_on or len(self._working) < self._agents

    def _start_next(self) -> None:
        """Start agents from the front of the line while there are places."""
        while self._line and self._has_place():
            agent_id = next(iter(self._line))
            start = self._line.pop(agent_id)
            self._working.add(agent_id)
            start()


def _load(path: Path) -> tuple[bool, int]:
    """The saved switch and setting; off with the default for a missing or unreadable file."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return False, DEFAULT_AGENTS
    except (OSError, ValueError) as error:
        logger.warning("Couldn't read %s (%s); throttled mode is off", path, error)
        return False, DEFAULT_AGENTS
    data = data if isinstance(data, dict) else {}
    agents = data.get(AGENTS_KEY)
    is_usable = type(agents) is int and 1 <= agents <= MAX_AGENTS
    # Only a literal true turns it on.
    return data.get(ON_KEY) is True, agents if is_usable else DEFAULT_AGENTS
