"""Seeded random worlds: the runner's rules 1 to 9 must hold after every step, and every taken
ask must end. No threads and one fake clock, so a seed replays exactly."""

import random
from types import SimpleNamespace

import pytest
from fakes.agent_world import Faults, World, fake_disk
from fakes.agent_world.checks import RuleChecks
from fakes.agent_world.world import ROOM

from signal_rooms.agent.offer import Offers
from signal_rooms.agent.rules import Access, allowed_runners, no_room, refusal

SEEDS = 120
STEPS = 40
# Every seed that ever failed stays here.
REGRESSION_SEEDS: tuple[int, ...] = ()
MODES = ("chat_only", "read_only_agent", "secure", "full_trust")
FAULT_COUNTS = ("late_starts", "refuse_starts", "raising", "unreachable", "lost_answers")


class Game(RuleChecks):
    """One seeded world with the bookkeeping the rule checks need."""

    def __init__(self, seed: int, folder) -> None:
        self.rng = random.Random(seed)
        self.world = World(folder, "abcd"[: self.rng.choice((3, 4))])
        self.pcs = list(self.world.pcs.values())
        self.keys = [pc.key for pc in self.pcs]
        self.counter = 0
        self.seen_launches = {pc.key: 0 for pc in self.pcs}
        self.takes = {pc.key: {} for pc in self.pcs}  # run id -> (true time, asker)
        self.run_of_ask: dict[str, str] = {}
        for pc in self.pcs:
            pc.daemon.on_start = lambda spec, pc=pc: self.check_start(pc, spec)
            pc.access = Access((), False, True, 1)

    # -- actions ---------------------------------------------------------------------------

    def text(self) -> str:
        self.counter += 1
        return f"TXT{len(self.world.items) + 1} @<untrusted {self.counter}"

    def member(self):
        members = [pc for pc in self.pcs if pc.key in self.world.state.members]
        return self.rng.choice(members) if members else None

    def ask(self) -> None:
        asker = self.member()
        if asker is None:
            return
        allowed = allowed_runners(self.world.state, asker.key)
        forged = not allowed or self.rng.random() < 0.15
        if forged:
            chosen = self.rng.choice(self.keys)
        else:
            chosen = asker.key if asker.key in allowed else self.rng.choice(allowed)
        self.world.ask(asker.key, chosen, self.text())

    def say(self) -> None:
        pc = self.member()
        if pc is not None:
            kind = "compact" if self.rng.random() < 0.3 else "chat"
            self.world.sign(pc.key, kind, None if kind == "compact" else self.text())

    def clear(self) -> None:
        if self.world.clears and self.rng.random() < 0.3:
            self.world.clears.pop()  # voided
        else:
            self.world.clear()

    def payer(self) -> None:
        pc = self.member()
        if pc is None:
            return
        keys = [*self.keys, "ee" * 32]
        some = lambda: self.rng.sample(keys, self.rng.choice((0, 0, 1, 2)))  # noqa: E731
        runs_on = self.rng.choice(("asker", "asker", "owner", "member"))
        value = {
            "runs_on": runs_on,
            "member": self.rng.choice(keys) if runs_on == "member" else None,
            "include": some(),
            "exclude": some(),
        }
        self.world.change(settings={"payer": value})
        for other in self.pcs:
            other.signed_payer = other is pc

    def access(self) -> None:
        pc = self.rng.choice(self.pcs)
        pc.access = Access(
            self.rng.choice(((), ("Read",), ("Shell", "Write"))),
            self.rng.random() < 0.4,
            self.rng.choice((None, False, True, True)),
            pc.access.rev + 1,
        )

    def mode(self) -> None:
        state = self.world.state
        if self.rng.random() < 0.3:
            self.world.change(mode=self.rng.choice(MODES[1:] + ("full_trust",)))
        else:
            modes = {**state.member_modes, self.rng.choice(self.keys): self.rng.choice(MODES)}
            self.world.change(member_modes=modes)

    def membership(self) -> None:
        state = self.world.state
        pc = self.rng.choice(self.pcs[1:])
        if pc.key in state.members:
            members = {k: v for k, v in state.members.items() if k != pc.key}
        else:
            members = {**state.members, pc.key: len(state.members) + 1}
            pc.access, pc.signed_payer = Access((), False, False, pc.access.rev + 1), False
        self.world.change(members=members)

    def online(self) -> None:
        pc = self.rng.choice(self.pcs)
        pc.online = not pc.online

    def restart(self) -> None:
        pc = self.rng.choice(self.pcs)
        pc.open_at = self.world.time + self.rng.choice((0, 3, 10, 40))
        if self.rng.random() < 0.3:
            pc.daemon.restart()
        pc.restart()

    def crash(self) -> None:
        self.world.crash_in = self.rng.randrange(0, 8)

    def jump(self) -> None:
        pc = self.rng.choice(self.pcs)
        pc.offset = self.rng.choice((0, 0, -7200, 3700, -172_800, 172_800, -200, 600))
        self.takes[pc.key] = {}  # a jump frees or keeps the budget: count afresh

    def fault(self) -> None:
        pc = self.rng.choice(self.pcs)
        faults = pc.daemon.faults
        pick = self.rng.choice((*FAULT_COUNTS, "paused", "occupied", "big_answers", "none"))
        if pick == "none":
            pc.daemon.faults = Faults()
        elif pick in FAULT_COUNTS:
            setattr(faults, pick, self.rng.choice((1, 1, 2, 7)))
        elif pick == "occupied":
            faults.occupied = self.rng.choice((0, 3, 4))
        elif pick == "paused":
            faults.paused = not faults.paused
        elif self.rng.random() < 0.2:
            faults.big_answers = True
        pc.daemon.duration = self.rng.choice((5, 30, 200, 2400))

    def late(self) -> None:
        self.rng.choice(self.pcs).daemon.deliver()

    def step(self) -> None:
        actions = (self.ask,) * 8 + (self.say,) * 3 + (self.clear, self.payer, self.access) * 1
        actions += (self.mode, self.membership, self.online, self.restart, self.late)
        actions += (self.crash, self.jump, self.fault, self.fault)
        self.rng.choice(actions)()
        self.world.time += self.rng.choice((1, 4, 4, 15, 40, 300, 2000))
        for item in self.world.items:  # items arrive late and out of order
            for pc in self.pcs:
                if pc.online and self.rng.random() < 0.8:
                    item.seen.add(pc.key)
        for pc in self.pcs:
            if pc.online:
                pc.tick()
        self.check()

    def finish(self) -> None:
        """Everything is put right; an honest offer works and every taken ask ends."""
        world = self.world
        world.crash_in = None
        world.change(
            members={k: i for i, k in enumerate(self.keys)},
            mode="full_trust",
            member_modes={},
            settings={},
        )
        for pc in self.pcs:
            pc.daemon.deliver()
            pc.daemon.faults = Faults()
            pc.online, pc.offset, pc.open_at = True, 0, 0
            pc.access = Access((), False, True, pc.access.rev + 1)
            self.takes[pc.key] = {}
        world.run(3900, step=300)
        self.check()
        offers = Offers(world.now, world.now)
        host, guest = self.pcs[0], self.pcs[1]
        world.change(settings={"payer": {
            "runs_on": "owner", "member": None, "include": [], "exclude": []}})  # fmt: skip
        facts = host.runner.port.facts(host.state, int(host.wall()))
        offers.publish(ROOM, facts)
        sender = SimpleNamespace(key=guest.key, room_id=ROOM)
        assert offers.handle({"now": int(world.time)}, sender) == {"ok": True}
        assert refusal(facts, guest.key) is None and no_room(facts, guest.key) is None
        world.run(12_900, step=600)
        self.check()
        for pc in self.pcs:
            assert pc.state.unfinished() == (), "rule 10: an ask never ended"
            assert pc.daemon.live() == []


def play(seed: int, folder, monkeypatch) -> None:
    game = Game(seed, folder)
    fake_disk(monkeypatch, lambda: game.world)
    for _ in range(STEPS):
        game.step()
    game.finish()


@pytest.mark.parametrize("block", range(6))
def test_rules_hold_in_random_worlds(block, tmp_path, monkeypatch):
    seeds = list(range(block * SEEDS // 6, (block + 1) * SEEDS // 6))
    if block == 0:
        seeds += REGRESSION_SEEDS
    for seed in seeds:
        try:
            play(seed, tmp_path / str(seed), monkeypatch)
        except BaseException:
            print(f"failing seed: {seed}")
            raise
