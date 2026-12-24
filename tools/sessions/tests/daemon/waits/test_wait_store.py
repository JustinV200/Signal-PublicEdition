"""WaitStore: what reaches waits.json and comes back."""

from pathlib import Path

from claude_sessions.daemon.waits.store import Wait, WaitStore


def test_a_lone_surrogate_does_not_stop_saving(tmp_path: Path) -> None:
    store = WaitStore(tmp_path / "waits.json")
    wait = Wait("w-00000001", "s-00000001", "the \ud800 run", 1.0, "item")

    store.save([wait], [])

    assert store.load() == ([wait], [])
