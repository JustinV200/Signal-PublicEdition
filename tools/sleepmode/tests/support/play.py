"""Plays one seed of the fake PC: random commands, keys, timers and kills, then the checks.

While it runs: changes happen only under the lock (or in a wake that didn't get it),
every actor ends, black is never saved as the lights' look, and a sleep given no time
keeps the pending one. Once quiet: nothing is dark without a keeper watching, the wake
time or a key brings everything back, and one more wake leaves nothing behind.
"""

from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

from support.turns import Actor
from support.world import START, World

import sleepmode.control.machine as machine
import sleepmode.control.state as state_module
import sleepmode.control.wake as wake_module
import sleepmode.control.wake_edit as wake_edit_module
import sleepmode.control.wake_lighting as wake_lighting_module
import sleepmode.keeper.run as keeper_run
from sleepmode import wiring
from sleepmode.control import SleepModeError, WakeEditError, drop_wake, move_wake

COMMANDS = ["sleep", "sleep", "sleep_timed", "wake", "wake", "move", "drop", "key", "timer"]
MAX_STEPS = 20_000
SETTLE_S = 90.0  # fake seconds the keepers get after the last command
ALARM_PASSED = timedelta(seconds=40)  # past wake_at, enough for the keeper's alarm
FAILING_RUNS = 0.2  # the share of seeds in which some calls fail
KILLING_RUNS = 0.4  # in which one process is killed
UNLOCKED_RUNS = 0.2  # and in which one wake command finds the lock file unusable

_STATE_MODULES = (state_module, machine, wake_module, wake_edit_module, wake_lighting_module)


def _patch_state(patch, world: World, kept: dict[str, object]) -> None:
    """Every state read and write takes a turn, and in some seeds fails."""
    load, save = state_module.load_state, state_module.save_state

    def keeper_load(path):
        world.turns.switch()
        if world.fails("read"):
            raise PermissionError("busy")
        return load(path)

    def command_load(path):
        actor = world.turns.current
        state = keeper_load(path)
        # A sleep given no time, starting while really asleep, must keep this one.
        if actor.name.startswith("sleep") and "timed" not in actor.name and actor.name not in kept:
            is_on = state is not None and state.is_asleep and state.keeper_pid is not None
            kept[actor.name] = state.wake_at if is_on and world.is_alive(state.keeper_pid) else None
        return state

    def stepped_save(path, state):
        world.step(f"save asleep={state.is_asleep} wake_at={state.wake_at}")
        if world.fails("save"):
            raise OSError("the disk is full")
        name = world.turns.current.name
        if state.is_asleep and kept.get(name) not in (None, state.wake_at):
            world.broken.append(f"{name} lost the wake time {kept[name]}: saved {state.wake_at}")
        save(path, state)

    for module in _STATE_MODULES:
        for name, fake in [("load_state_patiently", command_load), ("save_state", stepped_save)]:
            if hasattr(module, name):
                patch.setattr(module, name, fake)
    patch.setattr(wiring, "load_state", keeper_load)
    patch.setattr(wiring, "STATE_FILE", world.state_path)


def _patch(patch, world: World) -> None:
    _patch_state(patch, world, {})
    # Never the real ones: they'd black out whatever display has those coordinates.
    no_windows = SimpleNamespace(close=lambda: None)
    patch.setattr(keeper_run, "BlackoutWindows", lambda rects: no_windows)
    patch.setattr(keeper_run, "InputWatch", world.watch)
    patch.setattr(keeper_run, "wait_for_messages", world.wait_for_messages)
    clock = SimpleNamespace(monotonic=lambda: world.clock)
    patch.setattr(keeper_run, "time", clock)
    patch.setattr(wake_module, "time", clock, raising=False)
    for name in ("hold_awake", "release_awake", "pump_messages"):
        patch.setattr(keeper_run, name, lambda *args: None)
    patch.setattr(keeper_run, "_input_settings", lambda: None)


def _spawn(world: World, name: str, run, is_wake: bool = False) -> Actor:
    actor = world.turns.spawn(name, run)
    actor.is_wake = is_wake
    return actor


def _fire_timer(world: World, number: int) -> None:
    world.timer = None
    _spawn(world, f"timer{number}", lambda: world.sleep_mode.wake("schedule"), is_wake=True)


def _start(world: World, command: str, number: int) -> None:
    sm, rng = world.sleep_mode, world.rng

    def later() -> str:
        return (world.now() + timedelta(minutes=rng.randint(5, 600))).isoformat("T", "minutes")

    runs = {
        "sleep": lambda: sm.sleep(),
        "sleep_timed": lambda: sm.sleep(wake_at=later()),
        "wake": sm.wake,
        "move": lambda: move_wake(world.sleep_mode._deps, later()),
        "drop": lambda: drop_wake(world.sleep_mode._deps),
    }
    if command == "key":
        world.press_key()
    elif command == "timer":
        if world.timer is not None:
            world.clock += max(0.0, (world.timer - world.now()).total_seconds())
            _fire_timer(world, number)
    else:
        _spawn(world, f"{command}{number}", runs[command], is_wake=command == "wake")


def _kill(world: World, actor: Actor) -> bool:
    """Kill the actor, unless it's a Windows keeper: nothing wakes after that (a limit)."""
    is_keeper = actor.name.startswith("keeper")
    if is_keeper and not world.is_linux:
        return False
    world.trace.append(f"{world.clock:8.1f} KILL {actor.name}")
    world.has_been_killed = True
    if is_keeper:
        world.kill_keeper(world.keepers[int(actor.name.removeprefix("keeper"))])
    else:
        actor.killed = True
    return True


def _run(world: World, pending: list[str], kills_left: int = 0) -> None:
    """Start the pending commands at random moments and run until everything is quiet."""
    rng = world.rng
    number, quiet_since = len(world.turns.actors), None
    for _ in range(MAX_STEPS):
        if world.broken:
            return
        live = [a for a in world.turns.actors if a.is_runnable]
        busy = [a for a in live if not a.name.startswith("keeper")]
        if pending and (not busy or rng.random() < 0.04):
            number += 1
            _start(world, pending.pop(0), number)
            continue
        if not pending and not busy:
            quiet_since = world.clock if quiet_since is None else quiet_since
            if not live or world.clock - quiet_since > SETTLE_S:
                return
        else:
            quiet_since = None
        if not live:
            continue
        actor = rng.choice(live)
        if kills_left and rng.random() < 0.01:
            kills_left -= _kill(world, actor)
            continue
        world.turns.resume(actor)
        if actor.error is not None and not isinstance(
            actor.error, SleepModeError | WakeEditError | ValueError
        ):
            world.broken.append(f"{actor.name} raised {actor.error!r}")
    world.broken.append("still running after the step limit")


def _state(world: World):
    path = world.state_path
    return state_module.load_state(path) if path.exists() else None


def _keeper_of(world: World, state):
    """The live keeper of the sleep the state describes, watching or not; else None."""
    if state is None or not state.is_asleep or state.keeper_pid is None:
        return None
    return world.keepers[state.keeper_pid] if world.is_alive(state.keeper_pid) else None


def _check_quiet(world: World) -> None:
    state = _state(world)
    keeper = _keeper_of(world, state)
    if world.dark - world.missed and (keeper is None or not world.is_watching(keeper)):
        words = "no state" if state is None else f"asleep={state.is_asleep}"
        world.broken.append(f"dark {sorted(world.dark)} with no watching keeper ({words})")
    if world.has_failed or world.has_been_killed or world.has_run_unlocked or state is None:
        return
    if state.is_asleep and keeper is None:
        world.broken.append("asleep with no live keeper, and nothing went wrong")
    if not state.is_asleep and world.look != "day":
        world.broken.append(f"awake with the lights {world.look}, and nothing went wrong")


def _bring_back(world: World) -> None:
    """Really asleep: the wake time, or a key, ends it awake and lit."""
    state = _state(world)
    if _keeper_of(world, state) is None:
        return
    had_failed, world.has_failed = world.has_failed, False
    if world.rng.random() < 0.5 or state.wake_at is None:
        world.press_key()
    else:
        world.clock = max(world.clock, (state.wake_at + ALARM_PASSED - START).total_seconds())
        if world.timer is not None and world.timer <= world.now():
            _fire_timer(world, len(world.turns.actors))
    _run(world, [])
    state = _state(world)
    # A call that failed meanwhile may leave it interrupted (a limit), never dark.
    is_over = not state.is_asleep or (world.has_failed and _keeper_of(world, state) is None)
    if world.dark - world.missed or not is_over:
        world.broken.append(
            f"the key or wake time didn't end it: asleep={state.is_asleep}, dark={world.dark}"
        )
    world.has_failed = world.has_failed or had_failed


def _check_last_wake(world: World) -> None:
    world.can_fail = False
    world.unlockable.clear()
    _run(world, ["wake"])
    state = _state(world)
    left = []
    if state is not None and state.is_asleep:
        left.append("the state says asleep")
    if world.dark - world.missed:
        left.append(f"dark {sorted(world.dark)}")
    if world.look != "day":
        left.append(f"the lights are {world.look}")
    if world.timer is not None:
        left.append(f"a timer for {world.timer}")
    if any(k.actor.is_runnable for k in world.keepers.values()):
        left.append("a live keeper")
    if left:
        world.broken.append(f"after one last wake: {', '.join(left)}")


def play(seed: int, tmp_path: Path, monkeypatch) -> World:
    """Run one seed; world.broken says what failed, world.trace how it got there."""
    world = World(seed, tmp_path / f"state{seed}.json", FAILING_RUNS)
    with monkeypatch.context() as patch:
        _patch(patch, world)
        try:
            rng = world.rng
            # One sleep already on more often than not, then commands at random moments.
            pending = [rng.choice(COMMANDS) for _ in range(rng.randint(3, 7))]
            if rng.random() < 0.7:
                pending.insert(0, "sleep_timed")
            wakes = [f"wake{i + 1}" for i, c in enumerate(pending) if c == "wake"]
            if wakes and rng.random() < UNLOCKED_RUNS:
                world.unlockable.add(rng.choice(wakes))
            _run(world, pending, kills_left=1 if rng.random() < KILLING_RUNS else 0)
            for check in (_check_quiet, _bring_back, _check_last_wake):
                if not world.broken:
                    check(world)
        finally:
            world.turns.close()
    return world
