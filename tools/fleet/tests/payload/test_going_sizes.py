"""What the going list counts."""

from support.disk_pcs import pcs, put  # noqa: F401

from signal_fleet.payload import collect, going


def test_signal_s_size_leaves_out_what_stays_and_fleet_s_own_state(pcs):  # noqa: F811
    old, _ = pcs
    put(old.root / "tools" / "brief" / ".venv" / "big", b"x" * (3 << 20))
    put(old.root / "tools" / "fleet" / ".state" / "bundles" / "m" / "0", b"x" * (5 << 20))

    rows = {row.name: row for row in going(old.paths, old.sources(), None)}

    assert rows["Signal"].bytes < 1 << 20
    assert rows["Signal: virtualenvs"].bytes == 3 << 20
    assert "Signal: sign-ins and keys" not in rows
    notes = [note.words for note in collect(old.paths, old.sources(), None, "m1").notes]
    assert "Signal: virtualenvs: stays; made or signed in again (3.0 MB stays)" in notes
