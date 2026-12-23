"""Check a console button's action and arguments and turn it into a fixed plan to run.

Each plan names one step the console server runs itself (the voice hub's
start/stop, or one whiteboard or sleepmode CLI command with fixed arguments) plus
the words the console shows. Nothing from the page reaches a command except a
checked save name (only one in the whiteboard's current save list) and a checked
wake time (only one sleepmode reads, see sleep_plans.py).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from signal_console.actions.errors import ActionError
from signal_console.actions.quoting import quote_name
from signal_console.actions.sleep_plans import SleepStep, wake_text

# Actions that touch the same thing share a lock, so a double click (or a load
# during a calibrate) is refused while the first one runs.
VOICE_LOCK = "voice"
BOARD_LOCK = "board"
SLEEP_LOCK = "sleep"
# The tool a lock's actions belong to (the page's activity rows and Home read it).
LOCK_TOOLS = {VOICE_LOCK: "audiohub", BOARD_LOCK: "whiteboard", SLEEP_LOCK: "sleepmode"}

BOARD_LOAD = "board.load"
BOARD_UPDATE = "board.update"
SLEEP_ON = "sleep.on"
SLEEP_ON_DONE = "Sleep mode is on."
# The actions that name a save, and so need the saves read fresh from the whiteboard.
SAVE_ACTIONS = frozenset({BOARD_LOAD, BOARD_UPDATE})
TODO_REFRESHER = "todo"
TASKS_REFRESHER = "tasks"


@dataclass(frozen=True)
class HubStep:
    """Start (True) or stop (False) the voice hub, as `console hub start|stop` does."""

    start: bool


@dataclass(frozen=True)
class WhiteboardStep:
    """One `whiteboard ...` CLI command.

    Attributes:
        args: The arguments after `whiteboard` (fixed, apart from a checked save name).
        done_text: What the console says when it worked.
        shows_output: Add the command's first output line (calibrate and realign
            say what they found).
    """

    args: tuple[str, ...]
    done_text: str
    shows_output: bool = False


Step = HubStep | WhiteboardStep | SleepStep


@dataclass(frozen=True)
class ActionPlan:
    """A checked button click: what to show, which lock it holds, and what to run."""

    display_text: str
    lock: str
    step: Step

    @property
    def tool(self) -> str:
        """The tool this action belongs to, from its lock."""
        return LOCK_TOOLS[self.lock]


_TODO_SHOW = WhiteboardStep(("todo", "show"), "The to-do list is on the projector.")
_IDLE_SHOW = WhiteboardStep(("idle", "show"), "The idle board is on the projector.")
_TASKS_SHOW = WhiteboardStep(("tasks", "show"), "Redrew the task grid.", shows_output=True)
_FIXED_PLANS = {
    # The words match the page's buttons and Commands, so a chat row reads like the click.
    "voice.start": ActionPlan("Start voice", VOICE_LOCK, HubStep(start=True)),
    "voice.stop": ActionPlan("Stop voice", VOICE_LOCK, HubStep(start=False)),
    "board.todo": ActionPlan("Send to projector: to-do list", BOARD_LOCK, _TODO_SHOW),
    "board.idle": ActionPlan("Send to projector: idle board", BOARD_LOCK, _IDLE_SHOW),
    "board.realign": ActionPlan(
        "Realign whiteboard",
        BOARD_LOCK,
        WhiteboardStep(("realign",), "Realign finished.", shows_output=True),
    ),
    "board.calibrate": ActionPlan(
        "Full calibrate",
        BOARD_LOCK,
        WhiteboardStep(("calibrate",), "Calibration finished.", shows_output=True),
    ),
    "board.outline": ActionPlan(
        "Show board outline",
        BOARD_LOCK,
        WhiteboardStep(("fit", "show"), "The board outline is on the projector for 10 seconds."),
    ),
    "board.fit": ActionPlan(
        "Find board edges",
        BOARD_LOCK,
        WhiteboardStep(
            ("fit", "auto"), "Found the board's edges and fitted the projection to them."
        ),
    ),
    "board.stop": ActionPlan(
        "Stop whiteboard", BOARD_LOCK, WhiteboardStep(("stop",), "Whiteboard stopped.")
    ),
    "sleep.off": ActionPlan(
        "Wake", SLEEP_LOCK, SleepStep(("wake",), "Awake: the screens are back.")
    ),
}
# refresher (a save's meta.json, from a fixed enum) -> what board.update (the page's
# "Show live version") runs. It redraws from live data; it never loads the old save.
_REFRESH_STEPS = {TASKS_REFRESHER: _TASKS_SHOW, TODO_REFRESHER: _TODO_SHOW}


def plan_action(
    action: Any, args: Mapping[str, Any], saves: Mapping[str, str | None]
) -> ActionPlan:
    """Check a button click and return what to run.

    Args:
        action: One of voice.start, voice.stop, board.load, board.todo, board.idle, board.realign,
            board.calibrate, board.outline, board.fit, board.update, board.stop, sleep.on,
            sleep.off.
        args: The action's arguments; sleep.on takes an optional `wakeAt`; board.load and
            board.update need `name`
            (board.update still takes `{view: "todo"}` for the to-do list; the page
            no longer sends it, but a tab loaded before the update could still send it).
        saves: The whiteboard saves that exist now, each mapped to its refresher.

    Raises:
        ActionError: Unknown action, a name that isn't a current save, or
            board.update for a save with no refresher.
    """
    if action == BOARD_LOAD:
        name = _current_save(args, saves, BOARD_LOAD)
        # "--" ends the options, so a save named like "-x" is still read as the name.
        quoted = quote_name(name)
        step = WhiteboardStep(("load", "--no-ink", "--", name), f"Sent {quoted} to the projector.")
        return ActionPlan(f"Send to projector: {quoted}", BOARD_LOCK, step)
    if action == BOARD_UPDATE:
        return _update(args, saves)
    if action == SLEEP_ON:
        return _sleep_on(args)
    if isinstance(action, str) and action in _FIXED_PLANS:
        return _FIXED_PLANS[action]
    raise ActionError(f"unknown action {action!r}")


def _sleep_on(args: Mapping[str, Any]) -> ActionPlan:
    wake = wake_text(args.get("wakeAt"))
    if wake is None:
        return ActionPlan("Sleep now", SLEEP_LOCK, SleepStep(("sleep",), SLEEP_ON_DONE))
    step = SleepStep(("sleep", f"--wake={wake}"), SLEEP_ON_DONE)
    return ActionPlan(f"Sleep now until {wake}", SLEEP_LOCK, step)


def _update(args: Mapping[str, Any], saves: Mapping[str, str | None]) -> ActionPlan:
    if args.get("view") == TODO_REFRESHER:
        return ActionPlan("Update the to-do list", BOARD_LOCK, _REFRESH_STEPS[TODO_REFRESHER])
    name = _current_save(args, saves, BOARD_UPDATE)
    refresher = saves.get(name)
    quoted = quote_name(name)
    if refresher not in _REFRESH_STEPS:
        raise ActionError(f"the saved board {quoted} has no live data to redraw it from")
    return ActionPlan(f"Show live version: {quoted}", BOARD_LOCK, _REFRESH_STEPS[refresher])


def _current_save(args: Mapping[str, Any], saves: Mapping[str, str | None], action: str) -> str:
    """args' `name`, which must be one of the current saves."""
    name = args.get("name")
    if not isinstance(name, str) or name not in saves:
        raise ActionError(f"{action} needs the name of a current saved board")
    return name
