"""Tests for analysis_chamber.notify: brief and voice channels, personal runs, failure isolation."""

from pathlib import Path

import pytest
from signal_hub_notify import HubNote

from analysis_chamber.config import load_config
from analysis_chamber.notify import Notifier
from analysis_chamber.runs import Manifest, Status

pytestmark = pytest.mark.asyncio

FINDING = "Revenue fell 12% after the price change"
REPORT = Path("life/analyses/2026-11-16-pricing/report.html")
RUN_ID = "2026-11-16-pricing"


class Fakes:
    """Records every channel call; a channel named in `broken` raises instead."""

    def __init__(self, broken: tuple[str, ...] = ()) -> None:
        self.entries: list = []
        self.notes: list[HubNote] = []
        self.broken = broken

    def append(self, entry, now) -> None:
        if "brief" in self.broken:
            raise ValueError("brief down")
        self.entries.append(entry)

    async def deliver(self, note: HubNote) -> None:
        if "voice" in self.broken:
            raise RuntimeError("hub down")
        self.notes.append(note)


def make(fakes: Fakes) -> Notifier:
    return Notifier(load_config(Path("missing.toml")), fakes.append, fakes)


def manifest(personal: bool | None = False, **fields) -> Manifest:
    return Manifest(
        id=RUN_ID, question="Did the price change hurt revenue?", personal=personal, **fields
    )


async def test_done_sends_brief_and_voice() -> None:
    fakes = Fakes()
    await make(fakes).done(manifest(False), FINDING, REPORT)
    assert FINDING in fakes.entries[0].title
    assert str(REPORT) in fakes.entries[0].detail
    assert fakes.notes[0].text == f"Chamber run {RUN_ID} done, top finding: {FINDING}"


@pytest.mark.parametrize("personal", [True, None])
async def test_personal_run_leaks_no_finding(personal: bool | None) -> None:
    fakes = Fakes()
    opaque = manifest(personal)
    opaque.id = "2026-11-17-p-7f3a"  # the id a run gets at /start, whatever the question
    await make(fakes).done(opaque, FINDING, REPORT)
    text = fakes.entries[0].title + fakes.entries[0].detail + fakes.notes[0].text
    assert "Revenue" not in text and "price" not in text.lower() and "revenue" not in text.lower()
    assert "2026-11-17-p-7f3a" in text


async def test_progress_and_closed_send_nothing() -> None:
    fakes = Fakes()
    notifier = make(fakes)
    await notifier.progress(manifest(status=Status.RUNNING))
    await notifier.closed(manifest(status=Status.FAILED))
    assert not fakes.entries
    assert not fakes.notes


@pytest.mark.parametrize("broken", ["brief", "voice"])
async def test_one_channel_failing_does_not_stop_the_others(broken: str) -> None:
    fakes = Fakes(broken=(broken,))
    await make(fakes).done(manifest(False), FINDING, REPORT)
    sent = {"brief": fakes.entries, "voice": fakes.notes}
    assert all(calls for name, calls in sent.items() if name != broken)
