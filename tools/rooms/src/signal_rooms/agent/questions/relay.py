"""The runner's side of a question: post what its run asks, give it the asker's answer.

Part of agent/questions/. The items are the state: nothing is saved here, so a restart posts nothing
twice, and answering a question that no longer waits changes nothing.
"""

from signal_rooms.agent.port import RoomPort
from signal_rooms.chat import MAX_ASKED, question_fields
from signal_rooms.sessions_cli import Run, SessionsCli


def relay(port: RoomPort, sessions: SessionsCli, ask: str, row_run: str, run: Run) -> None:
    """One poll of the run `row_run` of `ask`, which `run` says is asking.

    Raises:
        SessionsError, ItemError, ChatError, OSError: try again on the next poll.
    """
    if run.question is None:
        return
    q, questions = run.question["q"], run.question["questions"]
    if questions is None:  # over an item's limits: skip it now, not after the wait
        sessions.answer(port.room_id, row_run, q, None)
        return
    thread = port.agent_thread()
    asked = [m for m in thread if m.kind == "question" and m.ask == ask]
    item = next((m for m in asked if m.extra["q"] == q), None)
    if item is None:
        # More than the limit wouldn't count, and would be posted again on every poll.
        if len(asked) < MAX_ASKED:
            port.post("agent", question_fields(ask, q, questions))
        else:
            sessions.answer(port.room_id, row_run, q, None)
        return
    answer = next(
        (m for m in thread if m.kind == "answer" and m.extra["question"] == item.hash), None
    )
    if answer is not None:
        sessions.answer(port.room_id, row_run, q, answer.extra["answers"])
