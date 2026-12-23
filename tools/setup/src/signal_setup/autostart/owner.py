"""Where a setup task's time lives: its tool's settings file (sched-groups plan, decision 10).

`set --when` writes the time there and re-runs the tool's register step (register.py), so the
Settings panel, the tool's page and the live task all read the same value. A tool that keeps
its own schedules (the contract, `schedules: true`) is refused: its times are changed through
its own rows.
"""

from pathlib import Path

from signal_setup import registry, settings
from signal_setup.autostart.register import register_task
from signal_setup.autostart.scheduler import AutostartRefused
from signal_setup.registry import Autostart


def owner_refusal(entry: Autostart) -> str | None:
    """Words refusing `set` for a contract tool (registry `schedules`), else None."""
    tool = registry.by_id(entry.tool)
    if not tool.schedules:
        return None
    return (
        f"{tool.name} keeps its own run times: change them on its page or its rows in the Scheduler"
    )


def setting_text(kind: str, value: list[str] | int) -> str:
    """The settings text for a parsed when: ["07:00","12:00"] -> "07:00, 12:00"; 30 -> "30"."""
    return ", ".join(value) if isinstance(value, list) else str(value)


def set_through_setting(root: Path, entry: Autostart, kind: str, value: list[str] | int) -> None:
    """Write the new time into the entry's setting, then re-run its register step
    (through register_task, which keeps -RunNow off).

    The settings file's old bytes are put back if the step fails or raises, so the file never
    claims a time the task doesn't have.

    Raises:
        AutostartRefused: the tool has no such setting, or the setting refused the value.
        RuntimeError: the register step failed (the file is restored first), or the restore
            itself failed (the words say what the file reads now).
    """
    tool = registry.by_id(entry.tool)
    schema = settings.load(tool.id)
    try:
        if schema is None:
            raise KeyError(f"{tool.id} has no settings")
        setting = settings.find(root, schema, entry.when_setting)
        path = root / setting.file
        before = path.read_bytes() if path.exists() else None
        settings.set_value(root, setting, setting_text(kind, value))
    except (KeyError, ValueError) as error:
        raise AutostartRefused(str(error)) from error
    failure = f"re-registering '{entry.task}' failed"
    try:
        # register_task runs the step with -RunNow taken off, so a re-register never starts a run.
        if register_task(root, entry):
            return
    except Exception as error:
        failure = f"re-registering '{entry.task}' failed ({error})"
    try:
        if before is None:
            path.unlink(missing_ok=True)
        else:
            path.write_bytes(before)
    except OSError as error:
        raise RuntimeError(
            f"{failure}, and {setting.file} couldn't be put back ({error}): it now reads "
            f"{setting_text(kind, value)} while the task kept its old time"
        ) from error
    raise RuntimeError(f"saved nothing: {failure}")
