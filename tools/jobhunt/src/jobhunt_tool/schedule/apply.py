"""Saves changed settings, pointing the scheduled task's triggers at them first."""

from jobhunt_tool import paths
from jobhunt_tool.errors import Refused
from jobhunt_tool.schedule.backend import apply_plan
from jobhunt_tool.schedule.plan import plan_for
from jobhunt_tool.schedule.task import Runner, TaskError, run_program
from jobhunt_tool.settings import Settings, save_settings


def save_with_task(
    old: Settings, new: Settings, runner: Runner = run_program, force: bool = False
) -> None:
    """Save `new` to config.toml. When the run times or days changed, set the task first.

    `force` sets the task even when the plan is unchanged: the task may have been edited by hand
    (a "changed outside Signal" row), and saving the same times must bring it back.

    A missing task is fine (the config is saved; `show` reports task 'missing'). If Task
    Scheduler refuses, nothing is saved and Refused carries its words.
    """
    plan = plan_for(new.schedule)
    if force or plan != plan_for(old.schedule):
        try:
            apply_plan(plan, runner)
        except TaskError as err:
            raise Refused(f"the scheduled task couldn't be changed: {err}") from err
    save_settings(new, paths.CONFIG_PATH)
