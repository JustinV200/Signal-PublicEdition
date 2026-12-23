"""What must hold in the randomized switch test: after every action, at every save, and
at the end.
"""

from claude_sessions.daemon import SessionStore
from claude_sessions.daemon.lifecycle import switch
from claude_sessions.daemon.room_mark import stronger
from claude_sessions.models import source_of


class SwitchChecks:
    """The checks of one sequence, mixed into it."""

    def check(self) -> None:
        """After every action."""
        live = self.world.live()
        assert len({one.agent_id for one in live}) == len(live), "two processes for one agent"
        assert len({one.session_id for one in live}) == len(live), "two on one conversation"
        self.check_file()
        assert not self.world.violations, self.world.violations

    def check_file(self) -> None:
        """The saved file names one model with its own conversation, and a switch's new one
        only once it has answered; no mark is ever lower."""
        if not self.file.exists():
            return
        world = self.world
        for record in SessionStore(self.file).load(is_read_only=True):
            conversation = record.claude_session_id
            source = world.sources.get(conversation)
            if source is None:
                world.violations.append(f"saved {conversation}, which no process ever had")
            elif source_of(record.model) is not source:
                world.violations.append(f"saved {record.model} with a {source} conversation")
            if conversation in world.switched and conversation not in world.answered:
                world.violations.append(f"saved {conversation} before its model answered")
            before = self.marks.get(record.id)
            if before is not None and stronger(record.room_mark, before) != record.room_mark:
                world.violations.append(f"{record.id}'s mark went down")
            self.marks[record.id] = record.room_mark

    async def check_end(self) -> None:
        self.check()
        assert not switch._tasks, "a switch never ended"
        for session in self.manager.all_sessions():
            state = session.record.state.value
            assert session.hold is None, "a hold is left"
            assert session.is_live or state != "working", "working with no process"
            assert state != "idle" or session.queued_count == 0, "idle with messages waiting"
        stopped = self.is_over
        if stopped:
            left = [(p.source, p.is_switch, p.is_closing, p.agent_id) for p in self.world.live()]
            states = [(s.record.id, s.record.state, s.is_live) for s in self.manager.all_sessions()]
            assert not left, f"a process runs after shutdown: {left} {states}"
        await self.manager.stop_all()
        assert not self.world.live(), "a process runs after every agent stopped"
        for text, turn_id in self.sent.items():
            count = self.world.prompts.count(text)
            assert count <= 1, f"{text} delivered {count} times"
            assert count or turn_id in self.dropped, f"{text} was lost without a word"
        for service in self.services:
            service.cancel()
