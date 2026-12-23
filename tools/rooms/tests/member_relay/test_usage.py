"""RelayUsage: adding up the sidecar's count by month, and keeping it on disk."""

from datetime import UTC, datetime

import pytest

from signal_rooms.member_relay.usage import MONTHLY_BYTES, USAGE_FILE, RelayUsage

DECEMBER = datetime(2026, 12, 31, tzinfo=UTC).timestamp()
JANUARY = datetime(2027, 1, 1, tzinfo=UTC).timestamp()
HALF = MONTHLY_BYTES // 2


@pytest.mark.parametrize(
    ("steps", "spent"),
    [
        ([HALF, MONTHLY_BYTES - 1], False),  # growth, not the sum of the totals
        ([HALF, MONTHLY_BYTES], True),
        ([HALF, "new link", HALF], True),  # the new sidecar counts from 0
        ([HALF, "restart", HALF], True),  # the count comes back from the file
        ([MONTHLY_BYTES, "new month"], False),
        ([HALF, "new month", MONTHLY_BYTES], False),  # only January's half counts
    ],
)
def test_counts_growth_across_sidecars_and_months(tmp_path, steps, spent):
    wall = [DECEMBER]
    usage = RelayUsage(tmp_path, clock=lambda: wall[0])
    for step in steps:
        if step == "new link":
            usage.new_link()
        elif step == "restart":
            usage = RelayUsage(tmp_path, clock=lambda: wall[0])
        elif step == "new month":
            wall[0] = JANUARY
        else:
            usage.add(step)
    assert usage.is_spent is spent


def test_a_damaged_file_starts_at_zero(tmp_path):
    (tmp_path / USAGE_FILE).write_text("[", encoding="utf-8")
    usage = RelayUsage(tmp_path, clock=lambda: DECEMBER)
    assert not usage.is_spent
    usage.add(MONTHLY_BYTES)
    assert RelayUsage(tmp_path, clock=lambda: DECEMBER).is_spent
