"""Where announcements go: spoken, or to the brief when there's no voice."""

from dataclasses import replace

from mail_digest.announce import Announcement
from mail_digest.memory import DigestState
from mail_digest.steps import announce_once, notify_for


def test_without_voice_nothing_is_spoken_and_nothing_is_kept_for_retry():
    briefed = []

    def to_brief(title, detail, source, untrusted):
        briefed.append((title, detail, source, untrusted))

    notify = notify_for("mail-digest", speak=lambda: False, to_brief=to_brief)
    notices = [Announcement("signin|me|week-1", "The me mail account needs signing in again.")]
    state = announce_once(DigestState(), notices, notify, now=1000)
    assert state.pending == ()  # no retry list
    assert "signin|me|week-1" in state.announced  # once per key
    # Untrusted, because the words come from the mail; no detail repeating the title.
    assert briefed == [("The me mail account needs signing in again.", "", "mail-digest", True)]
    # The next run has nothing new, so the brief hears nothing more.
    announce_once(replace(state), notices, notify, now=2000)
    assert len(briefed) == 1


def test_with_voice_a_down_hub_still_retries(monkeypatch):
    sent = []
    monkeypatch.setattr(
        "mail_digest.steps.delivery.send_notify", lambda text, source: sent.append(text) or False
    )
    notify = notify_for("mail-digest", speak=lambda: True, to_brief=lambda *a: 1 / 0)
    notices = [Announcement("due|2026-01-01|x", "Something is due.")]
    state = announce_once(DigestState(), notices, notify, now=1000)
    assert sent == ["Something is due."]
    assert [p.key for p in state.pending] == ["due|2026-01-01|x"]
