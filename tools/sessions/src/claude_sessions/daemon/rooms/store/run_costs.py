"""What each room's runs have cost on this PC: `<state>/room_costs.json`.

Part of daemon/rooms/store. {"v": 1, "rooms": {<room>: {"own_usd", "others_usd", "runs"}}}: the
owner's own asks apart from what other members had run. A run cut off by a crash is not
counted, a stopped or timed-out one counts as $0 (its cost only arrives at the turn's end), and a
failure here never affects a run.
"""

import json
import logging
import os
from pathlib import Path
from typing import Any

from claude_sessions.daemon.rooms.run_live import LiveRun

logger = logging.getLogger(__name__)

FILE_NAME = "room_costs.json"
VERSION = 1


def read_costs(state_dir: Path, room: str) -> dict[str, Any]:
    """This room's totals; zeros when it never ran or the file can't be read."""
    return _read(state_dir).get(room) or {"own_usd": 0.0, "others_usd": 0.0, "runs": 0}


def add_cost(state_dir: Path, live: LiveRun) -> None:
    """Count an ended run's cost; a run that never launched counts nothing."""
    if live.session is None:
        return
    try:
        rooms = _read(state_dir)
        total = read_costs(state_dir, live.spec.policy.room)
        total["own_usd" if live.spec.lane == "own" else "others_usd"] += (
            live.session.record.cost_usd
        )
        total["runs"] += 1
        rooms[live.spec.policy.room] = total
        path = state_dir / FILE_NAME
        temp = path.with_suffix(".tmp")
        temp.write_text(json.dumps({"v": VERSION, "rooms": rooms}), encoding="utf-8")
        os.replace(temp, path)
    except (OSError, TypeError, KeyError) as error:
        logger.warning("Couldn't count the cost of run %s: %r", live.spec.run, error)


def _read(state_dir: Path) -> dict[str, Any]:
    try:
        data = json.loads((state_dir / FILE_NAME).read_text(encoding="utf-8"))
        return dict(data["rooms"])
    except FileNotFoundError:
        return {}
    except (OSError, ValueError, TypeError, KeyError) as error:
        logger.warning("Can't read the room costs: %r", error)
        return {}
