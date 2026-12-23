"""One install seen by the order rule alone: the lines it holds and the places it saved."""

from signal_rooms.chat.order import Line
from signal_rooms.chat.order.rule import settle

T = 1_800_000_000
HOUR = 3600
DAY = 24 * HOUR
Y2K = 946_684_800
LIE = 2**53 - 1


def line(member, aseq, ts):
    """A line whose hash names its member and aseq."""
    return Line(f"{member}{aseq}", member, member, aseq, ts)


class Pc:
    """An install that keeps its places from pass to pass."""

    def __init__(self):
        self.lines, self.placed, self.spots, self.order = {}, {}, {}, []

    def copy(self):
        """The same install, to try a pass on without touching this one."""
        twin = Pc()
        twin.lines, twin.placed = dict(self.lines), dict(self.placed)
        return twin

    def see(self, now, *new):
        """One read at this PC's time `now`; the hashes in the order shown."""
        self.lines.update({item.hash: item for item in new})
        self.spots, changed = settle(list(self.lines.values()), self.placed, now)
        self.placed.update(changed)
        self.order = sorted(self.lines, key=self._key)
        return self.order

    def _key(self, item_hash):
        spot, item = self.spots[item_hash], self.lines[item_hash]
        return spot.at, spot.nth, item.author, item.aseq
