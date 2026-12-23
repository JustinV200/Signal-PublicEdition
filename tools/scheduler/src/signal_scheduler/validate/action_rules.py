"""check_action_rules: the checks that need more than the action's own fields.

- message_agent: the item must be that agent's own wait (owner `agent:<the action's
  agent>`), so no one can aim a wait at another agent. The runner checks again, with the
  creator too, before it sends.
- tool_command: the command must be an entry of the allowed commands list as config
  holds it now. Approval is checked at run time, not here, so an item can be saved before
  the list is approved.
- an agent trigger (agent finishes, needs approval) may not wake the agent it watches
  ("when main finishes, prompt main"): each run would fire it again.
"""

from signal_scheduler.checks import CheckContext, Errors
from signal_scheduler.commands import CommandListError, load_command_list
from signal_scheduler.items import AGENT_PREFIX
from signal_scheduler.triggers.signal import self_feeding_error


def check_action_rules(item: dict, ctx: CheckContext) -> Errors:
    """Field errors for an item whose fields are each valid on their own.

    Args:
        item: An item whose action and owner passed their own checks.
        ctx: Where the allowed commands list is.
    """
    action = item["action"]
    trigger = item["trigger"] if isinstance(item["trigger"], dict) else {}
    feeds_itself = self_feeding_error(trigger, action)
    if feeds_itself:
        return {"trigger.agent": feeds_itself}
    if action["kind"] == "message_agent" and item["owner"] != AGENT_PREFIX + action["agent"]:
        return {
            "action.agent": "A wait can only message its own agent: the owner must be "
            f"{AGENT_PREFIX}{action['agent']}."
        }
    if action["kind"] == "tool_command":
        return _check_command(action["command"], ctx)
    return {}


def _check_command(name: str, ctx: CheckContext) -> Errors:
    try:
        commands = load_command_list(ctx.config_file)
    except CommandListError as error:
        return {"action.command": f"Can't check it: {error}."}
    if name in commands:
        return {}
    known = ", ".join(sorted(commands)) or "none yet (add them in Scheduler > Advanced)"
    return {"action.command": f"There's no allowed command called {name}. Allowed: {known}."}
