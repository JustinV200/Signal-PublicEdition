"""Announcing on real git repos and a two-member room: what is refused, overlaps, ending."""

from collections.abc import Callable, Iterator
from types import SimpleNamespace

import pytest
from fakes.sync_cluster import ClusterFactory
from fakes.wip_repos import git, make_clone, make_remote

from signal_rooms.announce import AnnounceError, Deps, end_intents, start_intents
from signal_rooms.choices import agreed
from signal_rooms.code.intents import start_fields
from signal_rooms.code.repos import LINKS_FILE_NAME, LinkTarget, link_repo, set_rules


@pytest.fixture
def world(tmp_path) -> Iterator[Callable]:
    """`world(mode)`: a room of a and b; a has a linked clone."""
    factories: list[ClusterFactory] = []

    def build(mode: str = "secure") -> SimpleNamespace:
        factories.append(ClusterFactory(tmp_path / "cluster"))
        cluster = factories[-1].make("ab", mode=mode)
        cluster.settle()
        a = cluster["a"]
        clone = make_clone(tmp_path, make_remote(tmp_path), "clone-a")

        def target() -> LinkTarget:
            with agreed(a.engine, cluster.room_id) as agreement:
                return LinkTarget(a.install.state_dir, cluster.room_id, agreement)

        repo = link_repo(target(), clone.path)
        deps = Deps(a.engine, a.engine.content, a.install.state_dir, a.signer.pub)

        def intents() -> list[dict]:
            accepted = a.engine.content.accepted(cluster.room_id, "intent")
            return [fields for _, fields in accepted]

        return SimpleNamespace(
            cluster=cluster,
            clone=clone,
            repo=repo,
            deps=deps,
            intents=intents,
            rules=lambda **changes: set_rules(target(), repo.id, changes),
            start=lambda paths=("src/app.py",), folder=clone.path, task="work": start_intents(
                deps, str(folder), list(paths), task
            ),
        )

    yield build
    for factory in factories:
        factory.close()


def _unlinked(w) -> dict:
    other = w.clone.path.parent / "other"
    git(w.clone.path.parent, "init", "-q", "-b", "main", str(other))
    return {"folder": other}


def _twenty_live(w) -> dict:
    for n in range(20):
        w.start(task=f"task {n}")
    return {"task": "one more"}


def _under_excluded(w) -> dict:
    tree = w.clone.path / "secrets" / "tree"
    w.clone.git("worktree", "add", "-q", "-b", "feature", str(tree))
    return {"folder": tree}


def _broken_links(w) -> dict:
    [links] = w.deps.state_dir.rglob(LINKS_FILE_NAME)
    links.write_text("not json", encoding="utf-8")
    return {}


REFUSALS = {
    "worktree under an excluded folder": (_under_excluded, "sharing rules"),
    "unreadable links file": (_broken_links, "isn't in a repo linked"),
    "excluded path": (lambda w: {"paths": ["src/a.py", ".env"]}, "sharing rules"),
    "outside the shared folders": (
        lambda w: w.rules(folders=["src"]) and {"paths": ["docs/x.md"]},
        "sharing rules",
    ),
    "branch not shared": (lambda w: w.rules(branches=["release/*"]) and {}, "sharing rules"),
    "detached HEAD": (lambda w: w.clone.git("checkout", "-q", "--detach") and {}, "a branch first"),
    "unlinked repo": (_unlinked, "isn't in a repo linked"),
    "network path": (lambda w: {"folder": "//host/share"}, "full path"),
    "21st live intent": (_twenty_live, "End an earlier task"),
}


@pytest.mark.parametrize("case", [*REFUSALS, "room below Secure"])
def test_start_refuses(world, case):
    below = case == "room below Secure"
    w = world("read_only_agent" if below else "secure")
    setup, words = (lambda w: {}, "isn't in a repo linked") if below else REFUSALS[case]
    call = setup(w) or {}
    signed = len(w.intents())

    with pytest.raises(AnnounceError, match=words):
        w.start(**call)

    assert len(w.intents()) == signed


def test_start_from_a_worktree_reports_the_overlap(world, tmp_path):
    w = world()
    tree = tmp_path / "tree"
    w.clone.git("worktree", "add", "-q", "-b", "feature", str(tree))
    fields = start_fields(w.repo.id, "feature", ["src/"], "b's work")
    theirs = w.cluster.post("b", item_type="intent", **fields)
    w.cluster.settle()

    [row] = w.start(folder=tree)

    assert row["room"] == w.cluster.room_id
    [overlap] = row["overlaps"]
    assert overlap["member"] == w.cluster["b"].signer.pub
    assert overlap["paths"] == ["src/app.py"] and overlap["task"] == "b's work"
    assert theirs != row["intent"]


def test_the_same_start_signs_once_and_only_our_own_ends(world):
    w = world()
    fields = start_fields(w.repo.id, "main", ["docs/"], "b's work")
    theirs = w.cluster.post("b", item_type="intent", **fields)
    w.cluster.settle()
    ours = w.start()[0]["intent"]
    assert w.start()[0]["intent"] == ours
    missing = "0" * 64

    for _ in range(2):  # ending an ended one counts as ended, and signs nothing more
        assert end_intents(w.deps, [ours, theirs, missing]) == {
            "ended": [ours],
            "unknown": [theirs, missing],
        }

    assert sorted(f["intent"] for f in w.intents()) == ["end", "start", "start"]
