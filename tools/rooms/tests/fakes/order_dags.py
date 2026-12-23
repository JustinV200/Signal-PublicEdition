"""Fixed DAG shapes for the order tests: each builder returns (DagBuilder, named hashes)."""

from typing import Any

from fakes.fake_rules import DagBuilder


def base() -> tuple[DagBuilder, str, int]:
    """owner, managers m1 then m2, plain members a, b. Returns (builder, tip, chain length)."""
    b = DagBuilder()
    h = b.create("owner", "rec")
    for who in ("m1", "m2", "a", "b"):
        h = b.add(who, "join", h)
    h = b.add("owner", "promote", h, member="m1")
    h = b.add("owner", "promote", h, member="m2")
    return b, h, len(b.records)


def fork_then_same_subject(op: str) -> tuple[DagBuilder, dict[str, str]]:
    """The owner sets a subject, a member's note forks, then the owner sets it again on the note."""
    b, tip, _ = base()
    fields: dict[str, Any] = {"key": "name"} if op == "setting" else {}
    s1 = b.add("owner", op, tip, value="1", **fields)
    note = b.add("a", "note", tip, n=1)
    s2 = b.grind("owner", op, note, s1, value="2", **fields)  # pins S2 ahead of S1
    return b, {"S1": s1, "N": note, "S2": s2}


def rekick_after_rejoin() -> tuple[DagBuilder, dict[str, str]]:
    """x is kicked (K1, anchored by m1's note M), re-joins on a branch, and is kicked again."""
    b, tip, _ = base()
    tip = b.add("x", "join", tip)
    k1 = b.add("owner", "kick", tip, member="x")
    b.add("m1", "note", k1, n=0)  # anchors K1 so it is placed before N
    note = b.add("a", "note", tip, n=1)
    n2 = b.add("a", "note", note, n=2)
    x0 = b.add("x", "note", note, n=3)
    join = b.grind("x", "join", note, n2)
    x1 = b.add("x", "note", n2, n=4)
    k2 = b.add("owner", "kick", x1, member="x")
    return b, {"K1": k1, "N": note, "N2": n2, "X0": x0, "J": join, "X1": x1, "K2": k2}


def self_anchored_backdate() -> tuple[DagBuilder, dict[str, str]]:
    """m1 backdates a kick of b and builds a note on it; that self-built chain anchors nothing."""
    b, tip, _ = base()
    a1 = b.add("a", "note", tip, n=1)
    k = b.add("owner", "kick", a1, member="m1")
    lost = b.add("m1", "kick", tip, member="b")
    d = b.add("m1", "note", lost, n=2)
    return b, {"A1": a1, "K": k, "L": lost, "D": d}


def voided_anchor() -> tuple[DagBuilder, dict[str, str]]:
    """The owner note that anchors Y is voided by a rotate, so Y loses to the lower-hash X."""
    b, tip, _ = base()
    y = b.add("b", "setting", tip, key="name", value="y")
    x = b.grind("a", "setting", tip, y, key="name", value="x")
    q = b.add("b", "note", y, n=1)
    t = b.add("owner", "note", q, n=2)
    r = b.add("rec", "rotate_owner_key", x, new_key="new")  # not under Y: it must not anchor Y
    return b, {"Y": y, "X": x, "Q": q, "T": t, "R": r}


def thief_backdates_after_rotate() -> tuple[DagBuilder, dict[str, str]]:
    """After seeing the rotate, the stolen owner key backdates a kick and a promote below O."""
    b, tip, _ = base()
    o = b.add("m2", "note", tip, n=1)
    rot = b.add("rec", "rotate_owner_key", o, new_key="new")
    kick = b.grind("owner", "kick", tip, o, member="b")
    sock = b.grind("sock", "join", tip, o)
    promote = b.add("owner", "promote", sock, member="sock")
    return b, {"O": o, "R": rot, "kick": kick, "sock": sock, "promote": promote}


def thief_kick_anchored_by_manager() -> tuple[DagBuilder, dict[str, str]]:
    """A stolen-key kick at P that a manager built on, beside the rotate's parent O."""
    b, tip, _ = base()
    o = b.add("a", "note", tip, n=1)
    rot = b.add("rec", "rotate_owner_key", o, new_key="new")
    kick = b.add("owner", "kick", tip, member="b")
    seen = b.add("m1", "note", kick, n=2)  # anchors the kick; it must still lose to O
    return b, {"O": o, "R": rot, "kick": kick, "seen": seen}


def parked_conflict_blocks_child() -> tuple[DagBuilder, dict[str, str]]:
    """A failing same-subject entry (S1) must still be dropped as a conflict once S2 is placed."""
    b = DagBuilder()
    c = b.create("owner", "rec")
    jx = b.add("x", "join", c)
    jm = b.add("m", "join", jx)
    k = b.add("owner", "note", jm, n=0)
    s1 = b.add("y", "setting", jm, key="k", value="m")  # y never joined: fails its check
    s2 = b.add("owner", "setting", k, key="k", value="o")
    n = b.add("owner", "note", s2, n=1)
    s3 = b.add("x", "setting", n, key="l", value="x")
    kick = b.add("owner", "kick", s1, member="x")  # built on S1, so S1 must resolve first
    return b, {"S1": s1, "S2": s2, "S3": s3, "C": kick}
