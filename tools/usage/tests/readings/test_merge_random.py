"""Randomized rules for the window merge: honest but late reporters, failing polls, a bad clock.

Each seed plays one sequence against a small model of what must always hold, checked
through `decide` after every step. The model keeps its own list of what the guard owes;
it never asks the merge rules. A failure names its seed and step.

Left out, as accepted limits of ordering polls by the clock: a poll still running when the
clock is set back (it can replace a newer one), and after a set-back a newer poll that answers
once the clock is within a minute of the stored poll's time, or past it (it is refused).

Also left out: when reports with different reset times compete under a poll, only the higher
is kept, so once its reset time passes, the lower one with the later reset is no longer owed.
"""

import json
import random
from datetime import UTC, datetime, timedelta
from typing import NamedTuple

from usage.guard import GuardSettings, Limits, decide
from usage.readings import SOURCE_CLI, merge_rate_limits, merge_stream_windows

SEQUENCES = 300
STEPS = 40
START = datetime(2027, 1, 4, 12, tzinfo=UTC)
LIMIT = Limits().seven_day_pct
NOTICE_WITHIN = timedelta(minutes=16)  # 15 of trust plus 1 of clock skew
TRUST = timedelta(minutes=15)
SKEW = timedelta(minutes=1)
ACTIONS = ("climb", "reset", "poll", "failed_poll", "start_poll", "finish_poll")
ACTIONS += ("live", "idle", "wait", "jump")
WEIGHTS = (3, 2, 3, 2, 2, 3, 3, 3, 6, 1)


class Reading(NamedTuple):
    """What a reporter saw: usage, its window's reset time, when, and its place in the order."""

    value: int
    reset: datetime
    at: datetime
    order: int


class World:
    """The account's real usage, the PC clock, the state file and what the guard owes."""

    def __init__(self, rng):
        self.rng, self.now, self.state, self.order = rng, START, {}, 0
        self.real, self.reset, self.seen = 0, self.new_reset(START), []
        self.pending = []  # polls started and not yet answered
        self.owed = []  # readings at or over the limit that must still pause
        self.poll = None  # the newest-started good poll, while its window lasts
        self.poll_order = 0
        self.latest_reset = None  # the latest reset reported, for the no-poll rule
        self.reports = []  # reports whose window lasts
        self.outlasted = []  # (until, order): accepted limit, not owed from 'until' on
        self.jump_order = 0
        self.set_back_from = START  # the latest time the clock has been set back from

    def new_reset(self, now):
        hours = self.rng.randint(1, self.rng.choice((24, 144)))
        return now + timedelta(hours=hours)

    def read(self):
        self.order += 1
        self.seen.append((self.real, self.reset))
        return Reading(self.real, self.reset, self.now, self.order)

    def report(self, value, reset):
        self.order += 1
        reading = Reading(value, reset, self.now, self.order)
        if self.now < reset:
            beaten = False
            if self.poll is None:  # as before polls: a later reset is a newer window
                self.owed = [old for old in self.owed if old.reset >= reset]
                beaten = self.latest_reset is not None and reset < self.latest_reset
            self.latest_reset = max(reset, self.latest_reset or reset)
            if value >= LIMIT and not beaten:
                self.owed.append(reading)
            if not beaten:
                self.compete(reading)
        if self.rng.random() < 0.5:
            sent = {"used_percentage": value, "resets_at": reset.timestamp()}
            self.state = merge_rate_limits(self.state, {"seven_day": sent}, self.now)
        else:
            self.state = merge_stream_windows(self.state, _window(value, reset), self.now)

    def compete(self, new):
        """Note the accepted limit: a higher report that ends first takes a lower one with it."""
        if self.poll is None:  # without a poll, a later reset has replaced the older report
            self.reports = [old for old in self.reports if old.reset >= new.reset]
        if self.poll is not None:  # without a poll the later reset wins instead
            for old in self.reports:
                low, high = sorted((old, new), key=lambda reading: reading.value)
                if high.value > low.value and high.reset < low.reset:
                    self.outlasted.append((high.reset, low.order))
        self.reports.append(new)

    def start_poll(self):
        self.now += timedelta(seconds=1)  # no two polls start at the same moment
        self.pending.append(self.read())

    def finish_poll(self, poll):
        windows = _window(poll.value, poll.reset)
        self.state = merge_stream_windows(
            self.state, windows, self.now, SOURCE_CLI, read_at=poll.at
        )
        # A window that already ended, or a poll older than one that answered, says nothing.
        if self.now >= poll.reset or poll.order < self.poll_order:
            return
        # Accepted limit: started with the clock behind the stored poll, answered once it was
        # within a minute of that time or past it. The guard refuses it, so nothing is owed.
        if self.poll and poll.at < self.poll.at <= self.now + SKEW:
            return
        self.poll, self.poll_order = poll, poll.order
        # Only readings older than this poll are answered by it.
        self.owed = [old for old in self.owed if old.order > poll.order]
        if poll.value >= LIMIT:
            self.owed.append(poll)

    def expire(self):
        """Windows that ended are gone; the account starts a new one."""
        if self.now >= self.reset:
            self.real, self.reset = 0, self.new_reset(self.now)
        gone = {order for until, order in self.outlasted if self.now >= until}
        self.owed = [old for old in self.owed if self.now < old.reset and old.order not in gone]
        self.reports = [old for old in self.reports if self.now < old.reset]
        if self.poll and self.now >= self.poll.reset:
            self.poll = None
        if self.latest_reset and self.now >= self.latest_reset:
            self.latest_reset = None

    def step(self):
        action = self.rng.choices(ACTIONS, WEIGHTS)[0]
        if action == "climb":
            self.real = min(100, self.real + self.rng.randint(1, 60))
        elif action == "reset":  # a plan reset, which may move the reset time either way
            self.real = 0
            self.reset = self.rng.choice((self.reset, self.new_reset(self.now)))
        elif action == "poll":
            self.start_poll()
            self.finish_poll(self.pending.pop())
        elif action == "start_poll":
            self.start_poll()
        elif action == "finish_poll" and self.pending:  # in any order
            self.finish_poll(self.pending.pop(self.rng.randrange(len(self.pending))))
        elif action == "live":
            self.seen.append((self.real, self.reset))
            self.report(self.real, self.reset)
        elif action == "idle" and self.seen:  # an old value with its old reset time
            self.report(*self.rng.choice(self.seen))
        elif action == "wait":
            self.now += timedelta(minutes=self.rng.randint(0, 40))
        elif action == "jump":
            jump = timedelta(minutes=self.rng.choice((-1, 1)) * self.rng.randint(1, 60))
            if jump < timedelta(0):
                self.set_back_from = max(self.set_back_from, self.now)
                self.pending.clear()  # accepted limit: no poll runs across a set-back
            self.now += jump
            self.jump_order = self.order
        self.expire()
        self.state = json.loads(json.dumps(self.state))  # a restart reads the file back

    def check(self, where):
        result = decide(self.state, GuardSettings(), Limits(), self.now)
        # A set-back clock makes an old poll trusted again, so the deadline waits for it to return.
        since = (max(old.at, self.set_back_from) for old in self.owed)
        if any(self.now - at >= NOTICE_WITHIN for at in since):
            assert result["code"] == "over_limit", f"a reading over the limit was lost: {where}"
        poll = self.poll
        if poll and poll.order > self.jump_order and timedelta(0) <= self.now - poll.at <= TRUST:
            shown = result["windows"]["seven_day"]["used_pct"]
            assert shown == poll.value, f"a fresh poll was overruled: {where}"


def _window(value, reset):
    return {"seven_day": {"utilization": value / 100, "resets_at": reset.timestamp()}}


def test_the_merge_rules_hold_for_random_sequences():
    for seed in range(SEQUENCES):
        world = World(random.Random(seed))
        for step in range(STEPS):
            world.step()
            world.check(f"seed {seed}, step {step}")
