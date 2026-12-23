"""Rules 1 to 9, checked from what the fake daemons and the room really saw.

Part of tests/fakes/agent_world. Mixed into the random test's game, which provides `world`,
`pcs`, `takes`, `seen_launches` and `run_of_ask`.
"""

import re

from signal_rooms.agent import runner
from signal_rooms.agent.build import SKILL_NEEDS_FULL
from signal_rooms.agent.prompt import ASK_TOO_LONG, TRUSTED_LINE
from signal_rooms.agent.rules import allowed_runners
from signal_rooms.chat import agent_parts
from signal_rooms.log.rules import MODE_LEVELS, effective_mode

# The words a reply may be without a run's answer.
FIXED = (
    runner.STOPPED,
    runner.FAILED,
    runner.PAUSED,
    runner.TOO_LATE,
    ASK_TOO_LONG,
    SKILL_NEEDS_FULL,
)


class RuleChecks:
    """The checks a game runs at every start call and after every step."""

    def row_of(self, pc, run: str):
        return next((ask, row) for ask, row in pc.state.rows().items() if row.run == run)

    def check_start(self, pc, spec) -> None:
        """Rules 2, 4, 5 and 6, at the moment of every start call."""
        ask, row = self.row_of(pc, spec.run)
        state, asker = self.world.state, row.asker
        assert pc.key in allowed_runners(state, asker), "rule 2: payer"
        assert self.world.able(pc.key) and self.world.able(asker), "rule 2: mode"
        if asker != pc.key:
            consent = pc.access.contribute
            assert pc.signed_payer if consent is None else consent, "rule 2: consent"
        lower = min(MODE_LEVELS[effective_mode(state, k)] for k in (asker, pc.key))
        assert MODE_LEVELS[spec.policy.mode] <= lower, "rule 4: mode"
        assert spec.policy.picks in ((), pc.access.tool_picks), "rule 4: picks"
        assert asker == pc.key or not spec.policy.full_auto, "rule 4: full auto"
        line, frame = spec.text.split("\n")
        assert line.startswith(TRUSTED_LINE) and frame.count("<") == 2, "rule 5"
        self.check_history(pc, spec.text)

    def check_history(self, pc, text: str) -> None:
        """Rule 6."""
        assert "TOOL-" not in text
        current = len(self.world.clears)
        for number in re.findall(r"TXT(\d+)", text):
            item = self.world.items[int(number) - 1]
            assert self.world.stretch_of(item) == current, "rule 6: old text"
        for run in re.findall(r"answer of ([0-9a-f]{32})", text):
            assert any(
                self.world.stretch_of(i) == current
                for i in self.world.items
                if i.message.kind == "reply" and run in i.message.text
            ), "rule 6: old answer"

    def check(self) -> None:
        for pc in self.pcs:
            rows = pc.state.rows()
            self.check_launches(pc, rows)
            self.check_budget(pc, rows)
            live = set(pc.daemon.live())
            unfinished = {r.run for r in rows.values() if r.state != "done"}
            assert live <= unfinished, "rule 8: a run with no unfinished row"
        self.check_replies()

    def check_launches(self, pc, rows) -> None:
        """Rule 1."""
        runs = [spec.run for spec in pc.daemon.launches]
        assert len(runs) == len(set(runs)), "rule 1: a run started twice"
        by_run = {row.run: ask for ask, row in rows.items()}
        for run in runs[self.seen_launches[pc.key] :]:
            ask = by_run[run]
            assert self.run_of_ask.setdefault(ask, run) == run, "rule 1: two runs for one ask"
            message = next(i.message for i in self.world.items if i.message.hash == ask)
            assert message.runner == pc.key, "rule 1: not the named runner"
        self.seen_launches[pc.key] = len(runs)

    def check_budget(self, pc, rows) -> None:
        """Rule 3."""
        taken, now = self.takes[pc.key], self.world.time
        for row in rows.values():
            if row.asker != pc.key and row.run not in taken:
                taken[row.run] = (now, row.asker)
        recent = [asker for at, asker in taken.values() if at > now - 3600]
        assert len(recent) <= 30, "rule 3: room"
        assert all(recent.count(a) <= 12 for a in set(recent)), "rule 3: member"

    def check_replies(self) -> None:
        """Rules 7 and 9."""
        posted: dict[str, list] = {}
        for item in self.world.items:
            if item.message.kind == "reply":
                posted.setdefault(item.message.ask, []).append(item.message)
        for ask, replies in posted.items():
            texts = [m.text for m in replies]
            if len(texts) == 1 and texts[0] in FIXED:
                continue
            run = self.run_of_ask.get(ask)
            assert run is not None, "rule 7: a reply with no run"
            daemon = next(p.daemon for p in self.pcs if p.key == replies[0].author)
            parts = agent_parts(daemon.records[run].text)
            assert texts == parts[: len(texts)], "rules 7 and 9: not the run's answer in order"
