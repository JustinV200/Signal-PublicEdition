"""Replaced files kept on this PC: pruning keeps up with a burst and drops old ones."""

import pytest

from signal_rooms.files.conflicts import keep_replaced, replaced

DAY_S = 24 * 3600


@pytest.mark.parametrize("stuck", [False, True])
def test_a_burst_within_an_hour_stays_near_the_cap(tmp_path, monkeypatch, stuck):
    monkeypatch.setattr(replaced, "MAX_TOTAL_BYTES", 300)
    monkeypatch.setattr(replaced, "PRUNE_EVERY_BYTES", 250)
    file, now = tmp_path / "f.bin", 1e9
    state = tmp_path / "s"

    def keep(number, when):
        file.unlink(missing_ok=True)  # a kept hard link must not change with the next one
        file.write_bytes(bytes([number]) * 100)
        keep_replaced(state, file, f"{number:016x}", when)

    keep(0, now - 31 * DAY_S)
    rmtree = replaced.shutil.rmtree

    def refuse_the_oldest(folder):
        if folder.name == f"{0:016x}":
            raise PermissionError("read-only")
        rmtree(folder)

    if stuck:  # one folder that can't be deleted must not stop the rest being pruned
        monkeypatch.setattr(replaced.shutil, "rmtree", refuse_the_oldest)
    for number in range(1, 11):
        keep(number, now + number)
    kept = {path.parent.name: path.stat().st_size for path in state.glob("replaced/*/f.bin")}
    assert (f"{0:016x}" in kept) == stuck and f"{10:016x}" in kept
    assert sum(kept.values()) <= 300 + 250 + 100 * stuck
