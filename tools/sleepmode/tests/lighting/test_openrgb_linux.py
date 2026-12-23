"""Tests for the Linux OpenRGB backend, against a fake `openrgb` command."""

from collections.abc import Sequence

import pytest

from sleepmode.lighting.openrgb_linux import OpenRgbCliBackend
from sleepmode.lighting.step_guard import StepGuard


class FakeOpenRgb:
    """One device, saved profiles, and what was run. `saves` False makes -sp do nothing.
    `dark` is what a running server reports (None: no server; True: all black)."""

    def __init__(
        self, *profiles: str, saves: bool = True, loads: bool = True, dark: bool | None = False
    ) -> None:
        self.profiles, self.saves, self.loads = list(profiles), saves, loads
        self.dark = dark
        self.ran: list[str] = []

    def backend(self) -> OpenRgbCliBackend:
        return OpenRgbCliBackend("openrgb", self, looks_dark=lambda: self.dark)

    def __call__(self, argv: Sequence[str]) -> str:
        self.ran.append(" ".join(argv[1:]))
        match argv[1]:
            case "-l":
                return "0: Debug Keyboard\n  Type: Keyboard\n"
            case "-lp":
                return "".join(f"{n}: {name}\n" for n, name in enumerate(self.profiles))
            case "-sp" if self.saves:
                self.profiles.append(argv[2])
            case "-p":
                return "Profile loaded successfully" if self.loads else "Profile failed to load"
        return ""


@pytest.mark.parametrize(
    ("profiles", "expected_load", "snapshots"),
    [(("day",), "-p day", False), ((), "-p sleepmode-before", True)],
)
def test_off_snapshots_only_without_a_day_profile_and_restore_loads_it(
    profiles, expected_load, snapshots
) -> None:
    openrgb = FakeOpenRgb(*profiles)
    backend = openrgb.backend()
    report = backend.off(True, StepGuard())
    assert ("-sp sleepmode-before" in openrgb.ran) is snapshots
    assert "-c 000000" in openrgb.ran and bool(report.notes) is snapshots
    assert backend.restore(StepGuard()).lines[0].startswith("OpenRGB loaded")
    assert openrgb.ran[-1] == expected_load


@pytest.mark.parametrize("dark", [None, True], ids=["no server", "all black"])
def test_without_a_day_profile_or_a_look_to_save_the_lights_are_left_alone(dark) -> None:
    openrgb = FakeOpenRgb(dark=dark)
    report = openrgb.backend().off(True, StepGuard())
    assert not {"-sp sleepmode-before", "-c 000000"} & set(openrgb.ran)
    assert "left alone" in report.notes[0] and not report.lines


def test_with_no_snapshot_yet_even_a_second_sleep_takes_one() -> None:
    openrgb = FakeOpenRgb()
    openrgb.backend().off(False, StepGuard())
    assert "-sp sleepmode-before" in openrgb.ran and "-c 000000" in openrgb.ran
    openrgb.ran.clear()
    openrgb.backend().off(False, StepGuard())
    assert "-sp sleepmode-before" not in openrgb.ran and "-c 000000" in openrgb.ran


def test_an_unsaved_snapshot_leaves_the_lights_on_and_a_failed_load_is_a_note() -> None:
    openrgb = FakeOpenRgb(saves=False)
    with pytest.raises(OSError):
        openrgb.backend().off(True, StepGuard())
    assert "-c 000000" not in openrgb.ran
    broken = FakeOpenRgb("day", loads=False).backend()
    assert "failed to load" in broken.restore(StepGuard()).notes[0]


def test_a_restore_with_nothing_to_load_is_not_a_failure() -> None:
    report = FakeOpenRgb().backend().restore(StepGuard())
    assert report.notes and not report.has_failed  # so the wake stops owing it
