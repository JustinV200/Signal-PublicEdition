"""The handover's backup on the old PC: what it sees, and a stop while it runs."""

import pytest
from support.disk_pcs import git, put
from support.fleet_pcs import Programs

from signal_fleet.cli import new_side, old_side


def test_the_handover_s_backup_sees_no_bundles_and_a_stop_there_reruns(pair, monkeypatch):
    old = pair.old.pc.root
    state = pair.old.ctx.paths.state
    put(old / "tools" / "backup" / ".state" / "repo" / "config", "made up")
    real, seen = Programs._backup, []

    def backup(programs, args, stdin):
        if args[0] == "run":
            refs = git(old, "for-each-ref", "refs/fleet")
            seen.append((list(state.glob("bundles/*")), refs))
            if len(seen) == 1:
                raise KeyboardInterrupt
        return real(programs, args, stdin)

    monkeypatch.setattr(Programs, "_backup", backup)
    thread = pair.start_new(new_side.migrate_new)
    with pytest.raises(KeyboardInterrupt):
        old_side.migrate_old(pair.old.ctx)
    thread.join(60)

    pair.code.clear()
    thread = pair.start_new(new_side.migrate_new)
    assert pair.code.wait(20)  # its door is open again
    old_side.migrate_old(pair.old.ctx)
    thread.join(60)

    assert seen == [([], ""), ([], "")]
    assert "Backup has recorded the handover." in pair.old.text
    assert '"finished"' in pair.old.ctx.paths.departure.read_text(encoding="utf-8")
