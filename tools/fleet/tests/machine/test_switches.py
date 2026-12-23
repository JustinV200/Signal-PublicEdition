"""Turning Signal's switches off and giving them back, over both backends and a fake PC."""

import pytest
from support.fake_machine import Crash, FakePc, Task, make_paths

from signal_fleet.errors import FleetError
from signal_fleet.machine.systemd_units import SystemdSwitches
from signal_fleet.machine.windows_tasks import WindowsSwitches

WINDOWS_NAMES = {
    "console": "Signal console (Signal, port 8790)",
    "rooms": "Signal rooms daemon",
    "trading-desk": "Signal trading-desk daemon",
    "mail-digest": "Signal mail digest",
    "jobhunt": "Signal job applications",
    "unknown": "Signal Claude Remote Control",
    "sessions": "Signal sessions daemon",
}
LINUX_NAMES = {
    "console": "signal-console@8790.service",
    "rooms": "signal-rooms.service",
    "trading-desk": "signal-trading-desk.service",
    "mail-digest": "signal-mail-digest.timer",
    "jobhunt": "signal-jobhunt.timer",
    "unknown": "signal-homemade.service",
    "sessions": "signal-sessions.service",
}
TIMED = ("mail-digest", "jobhunt")


def build(tmp_path, system, *tools, **states):
    """A PC with a task per tool (all on; logon ones running), and its switches."""
    pc = FakePc(make_paths(tmp_path, "sessions"))
    names = WINDOWS_NAMES if system == "windows" else LINUX_NAMES
    for tool in tools:
        timed = tool in TIMED
        task = Task(
            tool=None if tool == "unknown" else tool,
            trigger="daily" if timed else "logon",
            running=not timed or system == "linux",  # an armed timer reads as running
        )
        for key, value in states.get(tool.replace("-", "_"), {}).items():
            setattr(task, key, value)
        pc.tasks[names[tool]] = task
    backend = WindowsSwitches if system == "windows" else SystemdSwitches
    return pc, backend(pc.paths, pc.run), names


@pytest.mark.parametrize("system", ["windows", "linux"])
def test_everything_named_signal_goes_off(tmp_path, system):
    pc, switches, names = build(
        tmp_path,
        system,
        "rooms",
        "mail-digest",
        "unknown",
        "jobhunt",
        "console",
        mail_digest={"running": False},
    )

    switches.all_off()
    switches.all_off()

    assert pc.on() == set()
    assert pc.running() == set()
    assert switches.still_on() == []
    stops = [c for c in pc.calls if "Stop" in c or c.startswith(("stop", "disable"))]
    assert names["console"] in stops[0]
    unknown = switches.not_setups({names[t] for t in ("rooms", "console")})
    assert {n for n, _ in unknown} == {names[t] for t in ("mail-digest", "unknown", "jobhunt")}


@pytest.mark.parametrize("system", ["windows", "linux"])
def test_a_job_run_is_never_stopped(tmp_path, system):
    pc, switches, names = build(tmp_path, system, "jobhunt", jobhunt={"running": True})
    if system == "linux":
        pc.tasks["signal-jobhunt.service"] = Task("jobhunt", enabled=False, running=True)
    else:
        pc.tasks[names["jobhunt"]].arguments = "-File C:\\x\\tools\\jobhunt\\run.ps1"
        pc.tasks[names["jobhunt"]].program = "C:\\bin\\conhost.exe"
        pc.add_process(
            700, 4, "C:\\bin\\conhost.exe", "conhost " + pc.tasks[names["jobhunt"]].arguments
        )
    before = switches.what_is_on()

    switches.all_off()

    assert not any(c.startswith("end") or ".Stop" in c for c in pc.calls)
    assert "stop signal-jobhunt.service" not in pc.calls
    assert switches.still_on()  # the proof names it instead
    assert not {"signal-jobhunt.service", "Signal job applications"} & set(before.running)


@pytest.mark.parametrize("system", ["windows", "linux"])
@pytest.mark.parametrize("crash_at", range(14))
def test_restore_gives_back_the_first_list(tmp_path, system, crash_at):
    pc, switches, names = build(
        tmp_path,
        system,
        "console",
        "rooms",
        "trading-desk",
        "mail-digest",
        "unknown",
        trading_desk={"enabled": False, "running": False},
    )
    first_on, first_running = pc.on(), pc.running()
    was_on = switches.what_is_on()
    pc.crash_after = crash_at

    for step in (switches.all_off, lambda: switches.restore(was_on)):
        try:
            step()
        except Crash:
            step()

    assert pc.on() == first_on
    assert pc.running() == first_running


@pytest.mark.parametrize("system", ["windows", "linux"])
@pytest.mark.parametrize("held", [("trading-desk",), ()])
def test_held_tools_stay_off(tmp_path, system, held):
    pc, switches, names = build(tmp_path, system, "rooms", "trading-desk", "console")
    was_on = switches.what_is_on()
    switches.all_off()

    words = switches.restore(was_on, held, ("trading-desk", "rooms"))

    expected = {names[t] for t in ("rooms", "trading-desk", "console") if t not in held}
    assert pc.on() == expected
    assert pc.running() == expected
    assert [w.split()[0] for w in words] == list(held)


@pytest.mark.parametrize("system", ["windows", "linux"])
@pytest.mark.parametrize(
    "tool, task, held, inactive, on, running, word",
    [
        ("rooms", {"enabled": False, "running": False}, (), (), True, True, None),
        ("mail-digest", {"enabled": False, "running": False}, (), (), True, None, None),
        ("jobhunt", {"enabled": False, "running": False}, (), (), True, None, None),
        ("rooms", None, (), (), None, None, "isn't set up here"),
        ("rooms", {"enabled": False, "running": False}, (), ("rooms",), False, False, "active"),
        ("rooms", {"enabled": False, "running": False}, ("rooms",), (), False, False, "ticked"),
        ("sessions", {"enabled": False, "running": False}, (), (), True, True, None),
    ],
)
def test_the_old_pcs_tools_go_on_here(
    tmp_path, system, tool, task, held, inactive, on, running, word
):
    present = () if task is None else (tool,)
    pc, switches, names = build(tmp_path, system, *present, **{tool.replace("-", "_"): task or {}})
    pc.inactive = set(inactive)
    nothing = switches.what_is_on()

    first = switches.restore(nothing, held, (tool,))
    second = switches.restore(nothing, held, (tool,))

    assert first == second
    assert [word in w for w in first] == ([True] if word else [])
    if task is not None:
        name = names[tool]
        assert (name in pc.on()) == on
        if running is None:  # waits for its time: a Windows task isn't started, a timer is armed
            running = system == "linux"
        assert (name in pc.running()) == running
    assert "signal-jobhunt.service" not in pc.running()


def test_sessions_without_a_unit_is_started_by_listing(tmp_path):
    pc, switches, _ = build(tmp_path, "windows")

    assert switches.restore(switches.what_is_on(), also=("sessions",)) == []
    assert pc.sessions_listed == 1


def test_a_switch_that_wont_go_on_fails_after_the_others(tmp_path):
    pc, switches, names = build(tmp_path, "windows", "rooms", "console")
    was_on = switches.what_is_on()
    switches.all_off()

    def run(argv, **options):
        if "rooms" in argv[-1] and "Enabled = $true" in argv[-1]:
            raise FleetError("access denied")
        return pc.run(argv, **options)

    with pytest.raises(FleetError, match="access denied"):
        WindowsSwitches(pc.paths, run).restore(was_on)
    assert names["console"] in pc.on()
