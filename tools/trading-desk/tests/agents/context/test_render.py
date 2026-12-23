"""render_pack: outside text (news headlines and symbols) is framed as untrusted data."""

import re
from dataclasses import replace
from decimal import Decimal as D

from trading_desk.agents.context import EarningsLine, QuarterEps, render_pack


def test_news_text_is_framed_as_untrusted(pack) -> None:
    text = render_pack(pack)
    headline = pack.flags[0].headline
    frame = re.search(r"<untrusted_flags_content>(.*)</untrusted_flags_content>", text, re.S)
    assert frame and headline in frame.group(1)
    assert text.count(headline) == 1  # nowhere outside the frame
    # Desk-owned numbers stay exact and plain.
    assert '"buying_power_left": "9000"' in text and "10.5" in text


def test_earnings_are_framed_and_compact(pack) -> None:
    quarter = QuarterEps("2026-09-30", D("1.1"), None, None)
    line = EarningsLine("XYZ", "2026-12-11", "after close", 2, quarters=(quarter,))
    text = render_pack(replace(pack, earnings=(line,)))
    frame = re.search(r"<untrusted_earnings_content>(.*)</untrusted_earnings_content>", text, re.S)
    assert frame and "2026-12-11 after close, in 2 trading days" in frame.group(1)
    assert '["2026-09-30", "1.1", "unknown", "unknown"]' in frame.group(1)
    assert "last_report" not in frame.group(1)  # none known: left out
    assert "untrusted_earnings" not in render_pack(pack)  # no section without data
