"""Tests for the voice fast-path table: which spoken requests skip main."""

import pytest

from audiohub.fast import FastCommand, FastPath


@pytest.mark.parametrize(
    ("request_text", "expected"),
    [
        ("Pause the music.", FastCommand("pause")),
        ("Play.", FastCommand("play")),
        ("Please skip this song!", FastCommand("next")),
        ("What's playing?", FastCommand("now_playing")),
        ("Set the volume to 40%.", FastCommand("volume", "40")),
        ("Play Bohemian Rhapsody, please.", FastCommand("play_search", "Bohemian Rhapsody")),
        ("Queue AC/DC.", FastCommand("queue", "AC/DC")),
        ("Good night.", FastCommand("sleep")),
        ("Good morning!", FastCommand("wake")),
        ("Brief me.", FastCommand("brief")),
        ("Start over.", FastCommand("new")),
        # These go to main.
        ("Volume 140.", None),
        ("Play my liked songs.", None),
        ("Pause the music after this song.", None),
        ("What's on my calendar today?", None),
    ],
)
def test_a_request_matches_a_fast_command_or_goes_to_main(request_text, expected):
    assert FastPath(run=lambda argv: "").match(request_text) == expected
