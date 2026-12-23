"""room_run_answer: the asker's answer (or skip) to a run's question; returns {ok}."""

from typing import Any

from claude_sessions.ipc.ops.room_args import ROOM
from claude_sessions.ipc.ops.room_question_args import ANSWERS, QUESTION
from claude_sessions.ipc.ops.room_run_args import RUN
from claude_sessions.ipc.ops.spec import OpContext, OpSpec


async def handle(ctx: OpContext, args: dict[str, Any]) -> Any:
    """`ok` is false when the question no longer waits, or the run isn't this room's."""
    from claude_sessions.daemon.rooms import room_runs

    runs = room_runs(ctx.manager)
    is_theirs = runs.result(args["room"], args["run"])["state"] != "unknown"
    ok = is_theirs and runs.questions.answer(args["run"], args["question"], args.get("answers"))
    return {"ok": ok}


OP = OpSpec("room_run_answer", (ROOM, RUN, QUESTION, ANSWERS), handle)
