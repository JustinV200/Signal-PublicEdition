"""A member's room folder with many synced files, for the delete brake tests.

Part of tests/fakes; used by `files/brake/`.
"""

from fakes.files_room import FakeClock, make_sync

from signal_rooms.files import FILE_VERSION, FileSync, SyncState
from signal_rooms.files.brake import send_held


class Room:
    """One member's FileSync with `count` synced files under dir/."""

    def __init__(self, tmp_path, count: int) -> None:
        self.sync, self.content, self.folder = make_sync(tmp_path)
        self.state = tmp_path / "files.json"
        self.names = [f"dir/{n:03}.txt" for n in range(count)]
        (self.folder / "dir").mkdir()
        for name in self.names:
            self.write(name)
        assert len(self.sync.tick(self.content)) == count

    def write(self, name: str, text: str | None = None) -> None:
        (self.folder / name).write_text(name if text is None else text, encoding="utf-8")

    def delete(self, names) -> None:
        for name in names:
            (self.folder / name).unlink()

    def tick(self, wait: float = 0.0) -> list[str]:
        """Let `wait` seconds pass and scan; the paths posted as deleted."""
        self.sync.brake.clock.now += wait
        return self.deletes(self.sync.tick(self.content))

    def deletes(self, records) -> list[str]:
        fields = [self.content.items.store.fields(r.hash) for r in records]
        return sorted(f["path"] for f in fields if f["sha256"] is None)

    def posted(self) -> list[str]:
        """Every path ever posted as deleted."""
        accepted = self.content.accepted(self.sync.room_id, FILE_VERSION)
        return sorted(f["path"] for _, f in accepted if f["sha256"] is None)

    def held(self) -> list[str]:
        return [item.path for item in self.sync.brake.held.items]

    def restart(self) -> None:
        state = SyncState(self.state)
        self.sync = FileSync(
            self.sync.room_id,
            self.folder,
            state,
            admission=lambda: "us",
            monotonic=FakeClock(),
        )

    def yes(self, shown) -> int:
        return send_held(self.sync, self.content, len(shown.items), shown.digest)
