"""ScheduleTools: the behaviour behind each schedule_* MCP tool.

Every tool is one `scheduler` CLI call through cli_call (so the validator, the token gate
and the store are the CLI's own), creator "main". A bad item comes back as a ToolError that
lists each field's problem in words. Every add or edit is logged to the brief ("main added
a schedule: Weekdays at 8:00 AM, prompt to main"). Item text comes back inside the
untrusted frame. Items made here can't be owned by an agent or carry a message_agent
action: agent waits come only from the sessions daemon (spec 7.18, D14).
"""

import asyncio
from pathlib import Path
from typing import Any

from mcp.server.mcpserver.exceptions import ToolError

from signal_scheduler.actions import action_kind
from signal_scheduler.actions.untrusted import MAIN_WARNING, marks_main
from signal_scheduler.client import ToolRunner
from signal_scheduler.items import AGENT_PREFIX
from signal_scheduler.mcp.cli_call import CREATOR, CliAnswer, call_cli
from signal_scheduler.mcp.frame import frame_item_text
from signal_scheduler.notify import send_notice
from signal_scheduler.triggers import trigger_kind

DEFAULT_OWNER = "main"
AGENT_ACTION = "message_agent"
NO_AGENT_ITEMS = (
    "Agent waits aren't made here: the sessions daemon makes them (wait_for). "
    "Leave out owner 'agent:...' and the message_agent action."
)


class ScheduleTools:
    """Backs every schedule_* MCP tool. Parameters are named as the tools' schemas show."""

    def __init__(self, state_dir: Path, run_tool: ToolRunner, **env_overrides: Any) -> None:
        """Args: state_dir: the scheduler's .state folder; run_tool: runs the brief's CLI;
        env_overrides: extra CliEnv fields (tests set the clock, zone and settings)."""
        self._state_dir = state_dir
        self._run_tool = run_tool
        self._overrides = env_overrides

    async def schedule_list(self) -> str:
        """See descriptions.SCHEDULE_LIST."""
        answer = await self._call(["list"])
        return self._framed("Every schedule:", self._need(answer)["items"])

    async def schedule_add(self, item: dict) -> str:
        """See descriptions.SCHEDULE_ADD."""
        self._refuse_agent_item(item)
        answer = await self._call(["add"], {"owner": DEFAULT_OWNER, **item})
        saved = self._need(answer)["item"]
        note = await self._log_to_brief("added", saved)
        return self._framed(f"Added schedule {saved['id']}.{note}{self._warning(saved)}", saved)

    async def schedule_edit(self, id: str, changes: dict) -> str:  # noqa: A002 - the tool's name
        """See descriptions.SCHEDULE_EDIT."""
        self._refuse_agent_item(changes)
        await self._refuse_agent_owned(id)
        saved = self._need(await self._call(["edit", id], changes))["item"]
        note = await self._log_to_brief("changed", saved)
        return self._framed(f"Saved schedule {saved['id']}.{note}{self._warning(saved)}", saved)

    async def schedule_pause(self, id: str) -> str:  # noqa: A002
        """See descriptions.SCHEDULE_PAUSE."""
        return await self._simple(["pause", id], "Paused")

    async def schedule_resume(self, id: str) -> str:  # noqa: A002
        """See descriptions.SCHEDULE_RESUME."""
        return await self._simple(["resume", id], "Resumed")

    async def schedule_delete(self, id: str) -> str:  # noqa: A002
        """See descriptions.SCHEDULE_DELETE."""
        return await self._simple(["delete", id], "Deleted")

    async def schedule_run(self, id: str) -> str:  # noqa: A002
        """See descriptions.SCHEDULE_RUN."""
        await self._refuse_agent_owned(id)
        queued = self._need(await self._call(["run", id]))["request"]
        return (
            f"Queued run {queued['request_id']} of {id}. The scheduler daemon runs it through "
            "its guards (caps, hours, usage), so check schedule_list or the history for the result."
        )

    async def schedule_preview(self, trigger: dict, count: int = 3) -> str:
        """See descriptions.SCHEDULE_PREVIEW."""
        body = self._need(await self._call(["preview", "--count", str(count)], trigger))
        runs = "\n".join(f"  {when}" for when in body["next_runs"]) or "  (no fixed times)"
        return f"{body['describe']}\nNext runs:\n{runs}"

    async def _simple(self, argv: list[str], verb: str) -> str:
        await self._refuse_agent_owned(argv[1])
        saved = self._need(await self._call(argv))["item"]
        return self._framed(f"{verb} schedule {saved['id']}.", saved)

    async def _call(self, argv: list[str], stdin: object = None) -> CliAnswer:
        return await asyncio.to_thread(call_cli, self._state_dir, argv, stdin, **self._overrides)

    @staticmethod
    def _need(answer: CliAnswer) -> dict:
        """The answer's JSON, or a ToolError saying in words what was refused."""
        if answer.ok:
            return answer.body
        errors = answer.body.get("errors")
        if errors:
            lines = [f"  {field}: {words}" for field, words in sorted(errors.items())]
            raise ToolError("Not saved. Fix these:\n" + "\n".join(lines))
        raise ToolError(answer.body.get("error", "The scheduler refused that."))

    @staticmethod
    def _refuse_agent_item(fields: dict) -> None:
        owner, action = fields.get("owner"), fields.get("action")
        is_agent_owner = isinstance(owner, str) and owner.startswith(AGENT_PREFIX)
        is_agent_action = isinstance(action, dict) and action.get("kind") == AGENT_ACTION
        if is_agent_owner or is_agent_action:
            raise ToolError(NO_AGENT_ITEMS)

    async def _refuse_agent_owned(self, item_id: str) -> None:
        """Refuse a change to a stored agent wait: the sessions daemon owns those (7.18)."""
        shown = await self._call(["show", item_id])
        # An unknown id is left to the real command, which says so in words.
        if shown.ok and str(shown.body["item"]["owner"]).startswith(AGENT_PREFIX):
            raise ToolError(NO_AGENT_ITEMS)

    @staticmethod
    def _warning(item: dict) -> str:
        """The words for a schedule that will mark main, said before it happens."""
        return f" {MAIN_WARNING}" if marks_main(item["trigger"], item["action"]) else ""

    @staticmethod
    def _framed(sentence: str, data: object) -> str:
        return f"{sentence}\n{frame_item_text(data)}"

    async def _log_to_brief(self, verb: str, item: dict) -> str:
        """Log "main <verb> a schedule: <when>, <what>" to the brief; a note if it failed."""
        trigger, action = trigger_kind(item["trigger"]["kind"]), action_kind(item["action"]["kind"])
        when = trigger.describe(item["trigger"]) if trigger else item["trigger"]["kind"]
        what = action.describe(item["action"]) if action else item["action"]["kind"]
        text = f"{CREATOR} {verb} a schedule: {when}, {what}"
        deliveries = await asyncio.to_thread(send_notice, ["brief"], text, self._run_tool)
        failed = [d.words for d in deliveries if not d.is_delivered]
        return f" (Not logged to the brief: {failed[0]}.)" if failed else ""
