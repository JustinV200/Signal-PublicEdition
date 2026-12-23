"""jobhunt's schedules contract (v2): the rows the console lists and the actions it sends."""

from jobhunt_tool.contract.actions import run_action
from jobhunt_tool.contract.rows import schedules_json

__all__ = ["run_action", "schedules_json"]
