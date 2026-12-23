"""Random turns against the scripted agent: what must always hold, from 300 fixed seeds.

The owner's actions happen at counted moments (the n-th event or card of a turn), not at
timed ones, so a seed replays the same sequence; where the agent's script and Signal run at
the same time, the interleaving is the machine's.
"""

import asyncio
import contextlib
from pathlib import Path

import psutil
import pytest
from support.acp_harness import STARTED, Run, do, only_new_processes
from support.acp_script import STRAY, Script

from claude_sessions.agents.acp import conversation
from claude_sessions.agents.acp.turn import (
    INTERRUPTED,
    OVERRUN_PROMPT,
    REFUSED_PROMPT,
    SKIPPED_PROMPT,
)
from claude_sessions.agents.events import AssistantText, TextDelta, ToolUse, TurnEnded
from claude_sessions.daemon.session.errors import SessionError

pytestmark = pytest.mark.asyncio

SEEDS = range(300)
AT_ONCE = 6
# No event, card or message for this long: the owner gives up and interrupts.
QUIET_S = 1.0
GRACE_S = 1.5  # Stands in for the 30 s an agent gets to obey a cancel.
ACTIONS = ("interrupt", "close", "model", "compact", "clear", "mode")
ACTION_WEIGHTS = (8, 2, 3, 1, 1, 1)


@pytest.fixture(autouse=True)
def _own_processes(monkeypatch):
    only_new_processes(monkeypatch)
    monkeypatch.setattr(conversation, "CANCEL_GRACE_S", GRACE_S)


class Sequence:
    """One seed run to its end."""

    def __init__(self, seed: int, folder: Path) -> None:
        self.script = Script(seed)
        self.rng = self.script.rng
        start = self.script.start()
        self.run = Run(folder, start=start, timeout_s=2.0 if "hang" in start else 90.0)
        self.started = 0
        self.allowed: set[str] = set()  # The keys the owner said yes to.
        self.open_at_end: list[int] = []
        self.afters = 0
        self.after_mark: int | None = None
        self._watch_reading()
        self.run.session._chat._ask = self._ask
        # A Stop while the agent starts: the first turn must end without its prompt.
        self.is_stopped_early = self.rng.random() < 0.15
        self.unsent: str | None = None  # That prompt.
        self.waiting: list[list] = []  # [moments left, card, answer]

    async def go(self) -> None:
        run = self.run
        try:
            starting = asyncio.create_task(run.session.start())
            if self.is_stopped_early:
                await asyncio.sleep(self.rng.choice((0, 0.05, 0.3)))
                await run.session.interrupt()
            await starting
        except SessionError:
            await run.session.close()
            assert run.left() == []
            return
        reader = asyncio.create_task(self._read())
        try:
            for _ in range(self.rng.randrange(1, 4)):
                self.script.turn = self.started
                if not await self._turn():
                    break
            await run.session.close()
            await asyncio.wait_for(reader, 30)
            self._check()
        finally:
            with contextlib.suppress(SessionError):
                await run.session.close()
            _kill_sleepers(run)
            reader.cancel()

    async def _ask(self, questions):
        """The owner skips one question in three."""
        if self.rng.random() < 0.33:
            return None
        return {questions[0].text: questions[0].options[0].label}

    async def _read(self) -> None:
        try:
            async for event in self.run.session.events():
                self.run.events.append(event)
                if isinstance(event, TurnEnded):
                    self.open_at_end.append(self.run.open_cards)
                    self.run.ends.append(event)
        except SessionError as error:
            self.run.death = str(error)
            assert self.run.death

    async def _turn(self) -> bool:
        """One Signal turn (a prompt, a compaction or a clear); False once the agent is gone."""
        run, rng = self.run, self.rng
        is_unsent = self.is_stopped_early and not self.started
        kind = "send" if is_unsent else rng.choices(("send", "compact", "clear"), (10, 1, 1))[0]
        rounds = self.script.rounds()
        if is_unsent:
            self.unsent = do(*rounds)
        before = len(run.events)
        self.after_mark = None  # Set while this turn has work after a reply still to be read.
        if (
            kind == "send"
            and not is_unsent
            and any("after" in step for steps in rounds for step in steps)
        ):
            self.after_mark = self.afters
        try:
            if kind == "send":
                await run.session.send(do(*rounds))
            else:
                await getattr(run.session, kind)()
        except SessionError:
            return False
        self.started += 1
        moments = sorted(rng.sample(range(8), rng.choice((0, 0, 1, 1, 2))))
        actions = [(at, rng.choices(ACTIONS, ACTION_WEIGHTS)[0]) for at in moments]
        await self._drive(actions, before)
        await self._wait_for_after()
        return True

    async def _drive(self, actions: list, before: int) -> None:
        """Answer cards and act at the chosen moments until the turn ends."""
        run = self.run
        seen_cards, moment, quiet, progress = len(run.cards), 0, 0.0, None
        while len(run.ends) < self.started:
            await asyncio.sleep(0.01)
            for card in run.cards[seen_cards:]:
                self.waiting.append([self.rng.choice((0, 0, 2, None)), card, self._yes()])
            seen_cards = len(run.cards)
            count = len(run.events) - before + len(run.cards)
            while actions and actions[0][0] <= count:
                await self._act(actions.pop(0)[1])
            now = (count, len(run.received()))
            quiet = 0.0 if now != progress else quiet + 0.01
            moment += now != progress
            progress = now
            self._answer(moment, quiet)
            if quiet > QUIET_S:
                await run.session.interrupt()
                quiet = 0.0

    def _yes(self) -> bool:
        return self.rng.random() < 0.6

    def _answer(self, moment: int, quiet: float) -> None:
        """Cards answered at once, two moments later (or when all is quiet), or never."""
        for entry in list(self.waiting):
            after, card, answer = entry
            if after is None:
                continue
            if after == 0 or quiet > 0.1:
                if not card.done():
                    card.set_result(answer)
                    if answer:
                        self.allowed.add(self.run.asked[self.run.cards.index(card)][0]["key"])
                self.waiting.remove(entry)
            else:
                entry[0] = after - 1

    async def _act(self, action: str) -> None:
        session = self.run.session
        with contextlib.suppress(SessionError):  # Refused mid-turn, or the agent is gone.
            if action == "model":
                await session.set_model("other")
            elif action == "mode":
                await session.set_permission_mode("plan")
            else:
                if action in ("compact", "clear") and session._chat.turn is None:
                    await self._wait_for_after()
                await getattr(session, action)()
                if action in ("compact", "clear"):
                    self.started += 1  # It landed between turns, so it is one of its own.

    def _watch_reading(self) -> None:
        """Count the agent's end-of-later-work marks as Signal reads them."""
        chat = self.run.session._chat
        read = chat.on_notification

        def counted(method: str, params: dict) -> None:
            read(method, params)
            self.afters += params.get("update", {}).get("sessionUpdate") == "_after_done"

        chat.on_notification = counted

    async def _wait_for_after(self) -> None:
        """Let work after the reply be read before the next turn, where it would count."""
        for _ in range(1000 if self.after_mark is not None else 0):
            if self.afters > self.after_mark or self.run.session._closing:
                break
            await asyncio.sleep(0.01)

    def _check(self) -> None:
        run = self.run
        # 1. One end per turn, with words when it failed.
        assert len(run.ends) == self.started, (self.started, run.ends)
        assert all(bool(end.error_detail) == end.is_error for end in run.ends), run.ends
        # 3. A Stop during the start: that turn's prompt is never sent.
        if self.unsent is not None:
            assert run.ends[0].error_detail == INTERRUPTED, run.ends[0]
            assert self.unsent not in run.prompts()
        # 2. A card shows only in the turn its call was asked in.
        assert all(given["turn"] == turn for given, turn in run.asked), run.asked
        # 2 and 5. An allow sent is one the owner gave, for that call, and only once.
        cancelled, allows = False, []
        for message in run.received():
            if message.get("method") == "session/prompt":
                text = message["params"]["prompt"][0]["text"]
                if text in (REFUSED_PROMPT, SKIPPED_PROMPT, OVERRUN_PROMPT):
                    assert not cancelled, "3: a follow-up after an interrupt"
                else:
                    cancelled = False
            elif message.get("method") == "session/cancel":
                cancelled = True
            elif (message.get("result") or {}).get("outcome", {}).get("optionId"):
                chosen = message["result"]["outcome"]["optionId"]
                assert chosen in ("once", "no"), chosen
                if chosen == "once":
                    key = message["id"]
                    assert not cancelled, "3: an allow after an interrupt"
                    assert key in self.allowed, f"2: allowed without a yes: {key}"
                    allows.append(key)
        assert len(allows) == len(set(allows)), allows
        # No card outlives its turn.
        assert not any(self.open_at_end) and run.open_cards == 0, self.open_at_end
        # 4. Nothing of the agent's is left.
        assert run.left() == []
        # 6. Nothing said outside a turn, or for another session, got through.
        said = [e for e in run.events if isinstance(e, TextDelta | AssistantText)]
        assert not any(STRAY in e.text for e in said), said
        assert not any(isinstance(e, ToolUse) and e.tool_use_id == "late" for e in run.events)


def _kill_sleepers(run: Run) -> None:
    """The unmarked sleepers the fake started outlive close by design; end them."""
    for _, pid in run.spawned():
        with contextlib.suppress(psutil.Error):
            process = psutil.Process(pid)
            if process.create_time() >= STARTED - 1 and "time.sleep(120)" in " ".join(
                process.cmdline()
            ):
                process.kill()


async def _one(seed: int, folder: Path) -> None:
    sequence = Sequence(seed, folder)
    async with asyncio.timeout(120):
        await sequence.go()


async def test_random_turns_keep_the_rules(tmp_path: Path):
    slots = asyncio.Semaphore(AT_ONCE)
    failures = {}

    async def checked(seed: int) -> None:
        async with slots:
            try:
                await _one(seed, tmp_path)
            except Exception as error:
                failures[seed] = f"{type(error).__name__}: {error}"[:600]

    await asyncio.gather(*(checked(seed) for seed in SEEDS))
    assert not failures, "failing seeds:\n" + "\n".join(
        f"  seed {seed}: {why}" for seed, why in sorted(failures.items())[:10]
    )
