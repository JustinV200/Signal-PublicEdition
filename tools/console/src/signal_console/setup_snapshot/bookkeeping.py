"""Which writes happened since a read started: the rules that stop a late read undoing a write.

Every patch or invalidate bumps a generation. A refresh remembers the generation it started
at; when it finishes, anything touched after that is newer than the read and must win.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field


@dataclass
class Bookkeeping:
    """Generation, per-tool touch marks and the tools a write left needing a re-read."""

    generation: int = 0
    touched: dict[str, int] = field(default_factory=dict)
    all_touched: int = -1
    # Both a patch and an invalidate can change a scheduled task.
    autostart_touched: int = -1
    dirty: dict[str, int] = field(default_factory=dict)
    all_dirty: int | None = None

    def touch(self, tools: Iterable[str] | None, *, is_dirty: bool) -> None:
        """Note a write to `tools` (None: all). `is_dirty` means readers must re-read them."""
        self.generation += 1
        self.autostart_touched = self.generation
        if tools is None:
            self.all_touched = self.generation
            if is_dirty:
                self.all_dirty = self.generation
            return
        for tool in tools:
            self.touched[tool] = self.generation
            if is_dirty:
                self.dirty[tool] = self.generation

    def kept_ids(self, started_at: int) -> set[str]:
        """Tools written to after a read that started at generation `started_at`."""
        return {tool for tool, gen in self.touched.items() if gen > started_at}

    def clear_dirty(self, tools: Iterable[str] | None, started_at: int) -> None:
        """Forget the dirty marks a finished read covered (a mark made during it stays)."""
        if tools is None:
            if self.all_dirty is not None and self.all_dirty <= started_at:
                self.all_dirty = None
            tools = list(self.dirty)
        for tool in tools:
            if self.dirty.get(tool, started_at + 1) <= started_at:
                del self.dirty[tool]
