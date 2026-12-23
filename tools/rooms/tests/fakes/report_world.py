"""A fake room for the join report tests: one shared list of entries, three installs that each know
a part of it, and a model of what must hold (the rule in membership/report/README.md).

Fast enough for hundreds of leaves, kicks and restarts. Used by membership/report/test_invariant.py.
"""

import random
import threading
from types import SimpleNamespace

from signal_rooms.membership.join import JoinError
from signal_rooms.membership.report import ReportService, service
from signal_rooms.store import RoomEntry, add_room, update_room
from signal_rooms.sync import Peer, PeerKind, Sender

ROOM = "ab" * 32
KEYS = {name: name * 64 for name in "abc"}  # a owns the room and stays


class View:
    """The replay of the entries one install knows; a new one after each change."""

    room_id = ROOM

    def __init__(self, entries):
        self.members, self.placed = set(KEYS.values()), set()
        voided = {e.body.get("voids") for e in entries}
        for entry in entries:
            op, who = entry.body["op"], entry.body.get("member", entry.author)
            if op == "kick" and (entry.body["refused"] or entry.hash in voided):
                continue
            (self.members.discard if op in ("kick", "leave") else self.members.add)(who)
            self.placed.add(entry.hash)

    def is_placed(self, entry_hash):
        return entry_hash in self.placed

    def has_member(self, key):
        return key in self.members


class Install:
    """One PC: what it knows of the log, its service, and what the model expects of it."""

    def __init__(self, world, name, state_dir):
        self.world, self.name, self.key, self.state_dir = world, name, KEYS[name], state_dir
        self.online, self.jobs, self.known = True, [], {}
        self.room_id, self.own_key, self.lock = ROOM, self.key, threading.RLock()
        self.log = SimpleNamespace(hashes=lambda: list(self.known), get=self.known.get)
        self.saved = None  # the last ticked text; `kept`: its membership hasn't ended since
        self.kept, self.gone = False, set()
        add_room(state_dir, RoomEntry(ROOM, "Room", str(state_dir / "copy"), "member", 1))
        self.index_status = "member"
        self.view = View([])
        self.restart()

    def restart(self):
        self.jobs.clear()
        engine = SimpleNamespace(
            rooms={ROOM: self},
            own_node=self.name,
            targets=lambda _: self.peers.values(),
            ticker=SimpleNamespace(is_offline=lambda node: not self.world.pcs[node].online),
        )
        deps = SimpleNamespace(
            engine=engine, clock=lambda: self.world.now, rooms_home=self.state_dir, me=self
        )
        self.service = ReportService(
            lambda: deps, self.state_dir, lambda _: service.NO_FACTS, self.jobs.append
        )

    @property
    def peers(self):
        return {n: Peer(n, k, PeerKind.MEMBER) for n, k in KEYS.items() if self.view.has_member(k)}

    def content_open(self):
        return self.view.has_member(self.key)

    def own_mode(self):
        return None

    def ended(self, key):
        """The entries that ended a membership of `key`, as far as this install knows."""
        return {
            e.hash
            for e in self.known.values()
            if (e.body["op"] == "leave" and e.author == key)
            or (
                e.body.get("member") == key
                and e.body["op"] == "kick"
                and e.hash in self.view.placed
            )
        }

    def learn(self, entries):
        before = self.ended(self.key)
        self.known.update((e.hash, e) for e in entries)
        self.view = View([e for e in self.world.entries if e.hash in self.known])
        if self.ended(self.key) != before:
            self.kept = False

    def set_status(self, status):
        update_room(self.state_dir, ROOM, status=status)
        self.index_status = status

    def tick(self):
        if self.saved and not self.kept and self.ended(self.key) != self.world.saved_at[self.saved]:
            self.gone.add(self.saved)
        self.service.tick()

    def shown(self):
        opt_in = self.service.mine(ROOM)["opt_in"]
        return opt_in["information"] if opt_in["ticked"] else None

    def holds(self):
        """Author key -> the text they share with us, for every report we list."""
        rows = self.service.list_reports(ROOM)
        return {row["key"]: row["report"]["opt_in"].get("information") for row in rows}


class World:
    """Three installs, the entries signed so far, and random steps checked against the model."""

    def __init__(self, seed, folder):
        self.random, self.now, self.entries, self.serial = random.Random(seed), 1e9, [], 0
        self.loss = 0.1  # how often a reply is lost
        self.saved_at = {}  # text -> the entries that had ended its author's memberships by then
        self.received_at = {}  # (receiver, author) -> the same, for the receiver
        self.pcs = {name: Install(self, name, folder / name) for name in KEYS}

    def sign(self, by, op, **body):
        self.serial += 1
        entry = SimpleNamespace(hash=f"{self.serial:064x}", author=by.key, body={"op": op, **body})
        self.entries.append(entry)
        by.learn([entry])
        return entry

    def sync(self):
        online = [pc for pc in self.pcs.values() if pc.online]
        union = {h for pc in online for h in pc.known}
        for pc in online:
            pc.learn([e for e in self.entries if e.hash in union])

    def rpc(self, deps, node, _room, _method, report):
        me, to = deps.me, self.pcs[node]
        if not (me.online and to.online and to.view.has_member(me.key) and to.content_open()):
            raise JoinError("no")
        try:
            to.service.handle(report, Sender(me.name, me.key, PeerKind.MEMBER, None, ROOM))
        except ValueError as error:
            raise JoinError(str(error)) from error
        self.received_at[to.name, me.key] = to.ended(to.key)
        if self.random.random() < self.loss:
            raise JoinError("reply lost")

    def step(self):
        rng, owner = self.random, self.pcs["a"]
        pc = rng.choice(list(self.pcs.values()))
        guest = self.pcs[rng.choice("bc")]
        self.now += rng.choice((1, 5, 61))
        match rng.choice(
            ("leave", "back", "kick", "refused", "void", "power", "save", "save", "restart")
            + ("collect", "sync", "sync", "reconcile", "tick", "tick", "tick", "look")
        ):
            case "leave" if guest.content_open():
                self.sign(guest, "leave")
                guest.set_status("removed")
            case "back" if guest.online and owner.online:
                self.sync()  # a rejoin and a reinstate look the same from here
                if not guest.content_open():
                    self.sign(owner, "reinstate", member=guest.key)
                    self.sync()
                    guest.set_status("member")
            case "kick" if owner.view.has_member(guest.key):
                self.sign(owner, "kick", member=guest.key, refused=False)
            case "refused":
                self.sign(guest, "kick", member=pc.key, refused=True)
            case "void" if kicks := [e for e in owner.known.values() if e.body["op"] == "kick"]:
                self.sign(owner, "rotate", voids=rng.choice(kicks).hash)
            case "power":
                pc.online = not pc.online
            case "save" if pc.index_status == "member":
                text = rng.choice((None, f"{pc.name}{self.serial}-{self.now}"))
                change = (
                    {"ticked": ["information"], "information": text} if text else {"ticked": []}
                )
                pc.service.save_opt_in(ROOM, change)
                # Saved while kicked, before the index noticed: it goes with the room.
                pc.saved, pc.kept = text, pc.content_open()
                self.saved_at[text] = pc.ended(pc.key)
            case "restart":
                pc.tick()  # writes what it holds
                pc.restart()
            case "collect":
                while pc.jobs:
                    pc.jobs.pop()()
            case "sync":
                self.sync()
            case "reconcile":
                pc.set_status("member" if pc.content_open() else "removed")
            case "tick":
                pc.tick()
            case "look":
                self.look(pc)

    def look(self, pc):
        """The rule, for one install at any moment."""
        shown = pc.shown()
        if pc.kept and pc.index_status == "member":
            assert shown == pc.saved
        if shown is None and not pc.kept:
            pc.gone.add(pc.saved)
        elif shown is not None:
            assert shown not in pc.gone and pc.ended(pc.key) <= self.saved_at[shown]
        for row in pc.service.list_reports(ROOM):
            author, text = row["key"], row["report"]["opt_in"].get("information")
            assert pc.view.has_member(author)
            assert pc.ended(pc.key) <= self.received_at[pc.name, author]
            assert text is None or pc.ended(author) <= self.saved_at[text]

    def settle(self):
        """Everyone online for a few minutes: far less than the hourly resend."""
        for pc in self.pcs.values():
            pc.online = True
        self.sync()
        for _ in range(7):
            self.now += 61
            for pc in self.pcs.values():
                pc.set_status("member" if pc.content_open() else "removed")
                while pc.jobs:
                    pc.jobs.pop()()
                pc.tick()
        inside = [pc for pc in self.pcs.values() if pc.content_open()]
        for pc in inside:
            self.look(pc)
            assert pc.holds() == {other.key: other.shown() for other in inside if other is not pc}
