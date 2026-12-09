"""render_pack: outside text (news headlines and symbols) is framed as untrusted data."""

import re

from trading_desk.agents.context import render_pack


def test_news_text_is_framed_as_untrusted(pack) -> None:
    text = render_pack(pack)
    headline = pack.flags[0].headline
    frame = re.search(r"<untrusted_flags_content>(.*)</untrusted_flags_content>", text, re.S)
    assert frame and headline in frame.group(1)
    assert text.count(headline) == 1  # nowhere outside the frame
    # Desk-owned numbers stay exact and plain.
    assert '"buying_power_left": "9000"' in text and "10.5" in text
