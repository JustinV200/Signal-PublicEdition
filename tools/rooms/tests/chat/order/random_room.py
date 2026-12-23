"""Random rooms for the order rule: a and b have right clocks, c's jumps, M lies.

Five installs read the same lines: a right clock, one that goes offline, one whose clock is set
back, c's own PC and a late joiner. Every pass of every install is checked.
"""

import random
from collections import Counter

from chat.order.installs import LIE, Y2K, Pc, T, line

from signal_rooms.chat.order import PULL_S, SLACK_S

STEPS = 80
LATE_JOIN_STEP = 50
RIGHT_CLOCK = ("right", "away", "late")


class Room:
    """One seeded room. `checks` counts the newest-is-last checks that were due and that ran."""

    def __init__(self, seed, checks: Counter):
        self.seed, self.checks = seed, checks
        self.random = random.Random(seed)
        self.now, self.off, self.back, self.away = T, 0, 0, False
        self.seq = dict.fromkeys("abcM", 0)
        self.sent = []
        self.pcs = {name: Pc() for name in ("right", "away", "setback", "own c")}
        self.clock_was = dict.fromkeys(self.pcs, 0)

    def run(self):
        for step in range(STEPS):
            self._tick()
            who, new = self._send()
            if step == LATE_JOIN_STEP:
                self.pcs["late"], self.clock_was["late"] = Pc(), 0
            for name, pc in self.pcs.items():
                if not (name == "away" and self.away):
                    self._sync(name, pc, who, new)
        self._check_true_order()

    def _tick(self):
        """Time passes; sometimes c's clock jumps, a clock is set back or an install goes."""
        r = self.random
        self.now += r.choice((2, 20, 120, 900))
        if r.random() < 0.15:
            self.off = r.choice((0, 120, -90, -7200, 300, -10800, 86400, Y2K - self.now))
        if r.random() < 0.08:
            self.back = r.choice((0, -90, -600, -7200, Y2K - self.now))
        if r.random() < 0.12:
            self.away = not self.away

    def _send(self):
        """(who, their new lines): one honest line, or a burst of the liar's."""
        r, now = self.random, self.now
        who, new = r.choice("abcM"), []
        for _ in range(r.choice((1, 5, 40)) if who == "M" else 1):
            self.seq[who] += 1
            ts = now + (self.off if who == "c" else 0)
            if who == "M":
                ts = r.choice((LIE, now + 86400, now + 400, now + 61, now, now - 5000, 0))
            new.append(line(who, self.seq[who], max(ts, 0)))
        self.sent += new
        return who, new

    def _sync(self, name, pc, who, new):
        """One install catches up, at times in two batches 5 s apart."""
        r = self.random
        offset = {"setback": self.back, "own c": self.off}.get(name, 0)
        now = self.now + offset
        if pc.lines and offset != self.clock_was[name]:
            self._see(name, pc, now - 1, [])  # the 2 s worker passes first
        self.clock_was[name] = offset
        got = [item for item in self.sent if item.hash not in pc.lines]
        r.shuffle(got)
        caught_up = len(got) > len(new)
        parts = [got]
        if caught_up and r.random() < 0.5:  # items are accepted in aseq order per member
            cut = {member: r.randint(0, self.seq[member]) for member in "abcM"}
            parts = [[item for item in got if item.aseq <= cut[item.author]]]
            parts.append([item for item in got if item.aseq > cut[item.author]])
        for i, part in enumerate(parts):
            self._see(name, pc, now - 5 * (len(parts) - 1 - i), part)
        if who != "M" and not caught_up:
            self._check_newest_is_last(name, pc, who, new[0].hash, now)

    def _see(self, name, pc, now, new):
        """A pass, checking what must always hold."""
        before, shown = pc.spots, pc.order
        order = pc.see(now, *new)
        where = f"seed {self.seed}, {name}"
        again = pc.copy()  # with nothing new, a pass now or a second later changes nothing
        for later in (now, now + 1):
            assert again.see(later) == order and again.placed == pc.placed, where
        assert all(spot.at <= now + SLACK_S for spot in pc.spots.values()), where
        for member in "abcM":
            seqs = [pc.lines[h].aseq for h in order if pc.lines[h].author == member]
            assert seqs == sorted(seqs), where
        old = set(shown)
        kept = [h for h in order if h in old]
        if kept == shown:
            return
        assert [h for h in kept if h[0] in "ab"] == [h for h in shown if h[0] in "ab"], where
        if name not in ("setback", "own c"):  # only a line placed just now may be pulled up
            moved = [h for h in shown if pc.spots[h][:2] != before[h][:2]]  # not placed_ts
            assert all(now - before[h].at <= PULL_S for h in moved), where

    def _check_newest_is_last(self, name, pc, who, newest, now):
        """A line just delivered is last, unless one of the accepted clock limits applies."""
        if name != "own c" and who == "c" and self.off < 0:
            return  # a slow sender
        if name == "own c" and who != "c" and self.off > 0:
            return  # this PC is ahead
        self.checks["due"] += 1
        if any(spot.at >= now and h != newest for h, spot in pc.spots.items()):
            return  # another line in the same second, or up to SLACK_S ahead
        self.checks["ran"] += 1
        assert pc.order[-1] == newest, f"seed {self.seed}, {name}"

    def _check_true_order(self):
        """a's and b's lines are in their true order wherever the clock was right."""
        floor, true = {}, {}
        for item in sorted(self.sent, key=lambda item: (item.author, item.aseq)):
            floor[item.author] = max(floor.get(item.author, 0), item.ts)
            true[item.hash] = (floor[item.author], item.author, item.aseq)
        for name in RIGHT_CLOCK:
            ab = [h for h in self.pcs[name].order if h[0] in "ab"]
            assert ab == sorted(ab, key=true.get), f"seed {self.seed}, {name}"
