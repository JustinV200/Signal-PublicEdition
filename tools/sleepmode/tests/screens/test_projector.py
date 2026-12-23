"""Tests for keeping the projector out of the displays that get darkened."""

import pytest
from support.fakes import MAIN, PROJECTOR, SIDE

from sleepmode.screens import split_projector


@pytest.mark.parametrize(
    ("monitors", "name_match"),
    [
        ([MAIN], "PROJ-1"),  # one monitor
        ([MAIN, SIDE], ""),  # two monitors, no projector configured
        ([MAIN, SIDE], "PROJ-1"),  # configured but unplugged
    ],
)
def test_no_named_display_means_every_display_is_darkened(monitors, name_match) -> None:
    assert split_projector(monitors, name_match) == (None, monitors)


def test_the_named_display_is_the_projector() -> None:
    assert split_projector([MAIN, PROJECTOR, SIDE], "proj-1") == (PROJECTOR, [MAIN, SIDE])
