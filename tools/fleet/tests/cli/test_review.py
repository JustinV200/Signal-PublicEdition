"""The failures T4b's review asked about: work that must survive, and words that must name a PC."""

import json
import platform
import re
import shlex
import subprocess

import pytest
from support.disk_pcs import commit, git, new_repo, put
from support.fleet_pcs import LOGIN, Pair, task
from support.stand_in_net import StandInNet

from signal_fleet import checklist
from signal_fleet.cli import new_side, old_side, undo
from signal_fleet.cli.main import build_parser, run_command
from signal_fleet.errors import FleetError, PeerRefused
from signal_fleet.link import Me, PeerPc
from signal_fleet.machine import proof
from signal_fleet.move import Checkout, RepoInfo
from signal_fleet.place import place_repo


def move(pair: Pair) -> None:
    thread = pair.start_new(new_side.migrate_new)
    old_side.migrate_old(pair.old.ctx)
    thread.join(60)
    assert not thread.is_alive(), pair.new.text
    assert pair.new_failure is None, f"{pair.new_failure!r}\n{pair.new.text}"


def fleet(side, *argv: str) -> int:
    return run_command(side.ctx, build_parser().parse_args(argv))


def fleet_refs(repo) -> list[str]:
    return git(repo, "for-each-ref", "--format=%(refname)", "refs/fleet").split()


def lines(side) -> str:
    return "\n".join(item.words for item in checklist.load(side.ctx.paths))


def printed_command(said: str) -> list[str]:
    """The `worktree add` command the checklist prints, as a shell would split it."""
    found = re.findall(r'`(git -C "[^`]*" worktree add [^`]*)`', said)
    assert found, said
    return shlex.split(found[0])


def run(argv: list[str], cwd) -> subprocess.CompletedProcess:
    """Run a printed git command from `cwd`, as the owner would."""
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run(argv, cwd=cwd, capture_output=True, text=True, creationflags=flags)


def test_work_that_could_not_be_placed_stays_in_the_ref_the_checklist_names(pair):
    old, new = pair.old.pc.root, pair.new.pc.root
    # Unseen by the check before "ready", and git then won't write over it.
    git(new, "update-index", "--assume-unchanged", "README.md")
    (new / "README.md").write_text("edited on the new PC\n")
    sha = commit(old, "not pushed", **{"README.md": "committed on the old PC\n"})
    put(old / "loose.txt", "loose on the old PC\n")

    move(pair)

    said = lines(pair.new)
    assert "state failed" in said, said
    named = [ref for ref in fleet_refs(new) if "/dirty/" in ref]
    assert named and named[0].rsplit("/", 2)[0] in said
    assert git(new, "show", f"{named[0]}:loose.txt") == "loose on the old PC"
    git(new, "merge-base", "--is-ancestor", sha, named[0])
    assert not (pair.new.ctx.paths.state / "arrived").exists()

    argv = printed_command(said)
    done = run(argv, new)
    assert done.returncode == 0, done.stderr
    assert (new / "README.md").read_text() == "edited on the new PC\n"
    got = new.parent / "Signal-from-old-pc"
    assert (got / "README.md").read_text() == "committed on the old PC\n"
    assert (got / "loose.txt").read_text() == "loose on the old PC\n"
    git(got, "merge-base", "--is-ancestor", sha, "HEAD")


def test_the_printed_command_gets_a_worktree_s_work_and_writes_over_nothing(pair):
    old, new = pair.old.pc.root, pair.new.pc.root
    theirs, mine = old.parent / "side work", new.parent / "side work"
    git(old, "worktree", "add", "-q", "-b", "side", str(theirs))
    sha = commit(theirs, "not pushed", **{"committed.txt": "committed there\n"})
    put(theirs / "README.md", "edited on the old PC\n")
    put(theirs / "loose.txt", "loose in the worktree\n")
    git(new, "worktree", "add", "-q", "--detach", str(mine))
    put(mine / "README.md", "my own uncommitted edit\n")
    taken = put(new.parent / "side work-from-old-pc" / "keep.txt", "was here\n")

    move(pair)

    said = lines(pair.new)
    argv = printed_command(said)
    done = run(argv, mine)
    assert done.returncode == 0, done.stderr
    assert (mine / "README.md").read_text() == "my own uncommitted edit\n"
    assert taken.read_text() == "was here\n"
    got = new.parent / "side work-from-old-pc-2"
    assert (got / "committed.txt").read_text() == "committed there\n"
    assert (got / "README.md").read_text() == "edited on the old PC\n"
    assert (got / "loose.txt").read_text() == "loose in the worktree\n"
    git(got, "merge-base", "--is-ancestor", sha, "HEAD")
    # Run a second time, it fails and changes nothing.
    put(got / "loose.txt", "worked on since\n")
    assert run(argv, mine).returncode != 0
    assert (got / "loose.txt").read_text() == "worked on since\n"


def test_a_bundle_that_cannot_be_read_says_where_the_work_still_is(tmp_path):
    target = new_repo(tmp_path / "repo")
    bad = put(tmp_path / "bad.bundle", "not a bundle")
    repo = RepoInfo(
        part="git:x",
        main=Checkout(str(target), "main", None, None, False),
        worktrees=(),
        branches=(),
        tags={},
        stashes=(),
        exclude="",
        remotes=(),
    )

    said = place_repo(repo, target, "m1", bundle=bad, replaced=tmp_path / "r", old="alpha")

    assert "The work is still on alpha" in said[0]


class Net(StandInNet):
    """One end of a move in either direction."""

    def __init__(self, me: str) -> None:
        super().__init__()
        self.name, self.other = me, None

    def me(self) -> Me:
        return Me(self.name, f"{self.name}.tail.test", LOGIN, 1)

    def my_other_pcs(self) -> list[PeerPc]:
        other = self.other.name
        return [PeerPc(other, f"{other}.tail.test", "127.0.0.1", f"{other}-id", "linux", True, "")]

    def connect(self, pc, timeout_s):
        self.port = self.other.port
        return super().connect(pc, timeout_s)


def one_way(pair: Pair, source, target) -> None:
    """A whole move from the `source` side to the `target` side."""
    pair.code.clear()
    say = source.said.append  # the source may have been the one that showed codes
    source.ctx.say = lambda *parts: say(" ".join(map(str, parts)))

    def target_say(words: str) -> None:
        target.said.append(words)
        if "The code for this move:" in words:
            pair.code_text = words.split(":", 1)[1].strip()
            pair.code.set()

    target.ctx.say = target_say
    source.answers = {
        "Its number": "1",
        "The code on": pair.typed_code,
        "Type the new PC's name": target.ctx.net.name,
        "Hand over now": "yes",
    }
    target.answers = {"Type `receive`": "receive"}
    pair.new_failure = None
    thread = pair.start_new(new_side.migrate_new) if target is pair.new else None
    if thread is None:
        saved, pair.new = pair.new, target
        thread = pair.start_new(new_side.migrate_new)
        pair.new = saved
    old_side.migrate_old(source.ctx)
    thread.join(60)
    assert not thread.is_alive(), target.text
    assert pair.new_failure is None, f"{pair.new_failure!r}\n{target.text}"


def test_a_second_move_to_the_same_pc_offers_its_lines_again(pair):
    a, b = Net("alpha"), Net("beta")
    a.other, b.other = b, a
    pair.old.ctx.net, pair.new.ctx.net = a, b
    own = pair.new.pc.root / "tools/trading-desk/config.toml"
    put(own, 'data = "elsewhere"\n')

    one_way(pair, pair.old, pair.new)
    held = [item for item in checklist.open_items(pair.new.ctx.paths) if item.holds]
    assert held
    pair.new.answers["done / later / quit"] = "done"
    fleet(pair.new, "checklist")
    assert not checklist.open_items(pair.new.ctx.paths)

    one_way(pair, pair.new, pair.old)
    one_way(pair, pair.old, pair.new)

    again = [item for item in checklist.open_items(pair.new.ctx.paths) if item.holds]
    assert [item.id for item in again] == [item.id for item in held]
    assert task("trading-desk") not in pair.new.programs.on()


def test_what_the_new_pc_cannot_turn_off_is_said_on_both(pair, monkeypatch):
    monkeypatch.setattr(proof, "LIMIT_S", 0)
    monkeypatch.setattr(platform, "node", lambda: "the-new-one")
    lock = pair.new.ctx.paths.rooms_state / "daemon.lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    real = proof.hold  # as if its daemon held the lock
    monkeypatch.setattr(proof, "hold", lambda path: path != lock and real(path))
    pair.start_new(new_side.migrate_new)

    with pytest.raises(FleetError) as stopped:
        old_side.migrate_old(pair.old.ctx)

    words = "on the-new-one, close the rooms daemon, then run this again"
    assert words in str(stopped.value)
    assert words in pair.new.text


def test_a_start_refused_for_its_identity_names_that_pc(pair, monkeypatch):
    monkeypatch.setattr(platform, "node", lambda: "the-new-one")
    move(pair)
    # Moved here already, then asked again: the new PC has an identity of its own.
    pair.old.ctx.paths.departure.unlink()
    pair.old.ctx.paths.away.unlink()
    state = pair.old.pc.root / "tools/rooms/.state"
    (state / "identity.moved.json").replace(state / "identity.json")
    pair.code.clear()
    pair.new.said.clear()
    pair.start_new(new_side.migrate_new)

    with pytest.raises(PeerRefused, match="the-new-one has its own rooms identity"):
        old_side.migrate_old(pair.old.ctx)
    assert "the-new-one has its own rooms identity" in pair.new.text


def test_a_reinstalled_new_pc_is_answered_with_take_back(pair):
    move(pair)
    record = pair.old.ctx.paths.departure
    saved = json.loads(record.read_text())
    record.write_text(json.dumps({**saved, "phase": "moved"}))
    pair.new.ctx.paths.arrival.unlink()
    (pair.new.pc.root / "tools/rooms/.state/identity.json").unlink()
    pair.code.clear()
    pair.start_new(new_side.migrate_new)

    with pytest.raises(FleetError, match="fleet take-back"):
        old_side.migrate_old(pair.old.ctx)


@pytest.mark.parametrize("run", ["checklist", "migrate"])
def test_staging_left_by_a_run_that_died_after_finishing_is_cleared(pair, run):
    move(pair)
    left = put(pair.new.ctx.paths.state / "arrived" / "m" / "files" / "env", "API_KEY=x\n")
    if run == "checklist":
        pair.new.answers["done / later / quit"] = "quit"
        fleet(pair.new, "checklist")
    else:
        pair.code.clear()
        pair.start_new(new_side.migrate_new)
        assert pair.code.wait(20)
    assert not left.exists()


def test_a_cancel_still_drops_what_was_fetched(pair):
    pair.old.answers["Hand over now"] = "no"
    thread = pair.start_new(new_side.migrate_new)
    put(pair.old.pc.root / "loose.txt", "loose\n")
    old_side.migrate_old(pair.old.ctx)
    assert fleet_refs(pair.new.pc.root)
    undo.cancel(pair.old.ctx)
    thread.join(30)
    assert not fleet_refs(pair.new.pc.root)
