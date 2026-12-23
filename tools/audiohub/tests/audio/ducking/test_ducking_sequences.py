"""Fixed sequences of the ducking rule, against the fake sound server.

Each one once broke it; test_ducking_rule.py searches for new ones.
"""

import pytest

from .conftest import HubDied, die


def user_changes_during_speech(ducker, server, restart):
    ducker.duck()
    server.set_by_user("1", 0.5)
    ducker.restore()
    return {"1": 0.5}


def user_changes_between_two_ducks(ducker, server, restart):
    server.open()
    ducker.duck()
    server.set_by_user("1", 0.5)
    ducker.duck()  # must not take stream 2's ducked level for its original
    ducker.restore()
    return {"1": 0.5, "2": 0.8}


def a_stream_opens_during_the_fade_down(ducker, server, restart):
    server.arm(2, lambda s: s.open())
    ducker.duck()
    ducker.restore()
    return {"1": 0.8, "2": 0.8}


def a_stream_opens_during_the_fade_back(ducker, server, restart):
    ducker.duck()
    server.arm(2, lambda s: s.open())
    ducker.restore()
    return {"1": 0.8, "2": 0.8}


def a_stream_closes_during_the_fade_back(ducker, server, restart):
    server.open()
    ducker.duck()
    server.arm(3, lambda s: s.close("2"))
    ducker.restore()
    server.set_by_user("1", 0.5)
    ducker.duck()
    ducker.restore()
    return {"1": 0.5}


def the_hub_dies_while_ducking_a_late_stream(ducker, server, restart):
    # Five fade steps, then the sixth set is the late stream's.
    server.arm(2, lambda s: (s.open(), s.arm(2, die)))
    with pytest.raises(HubDied):
        ducker.duck()
    restart()
    return {"1": 0.8, "2": 0.8}


def the_user_changes_then_the_hub_dies_fading_back(ducker, server, restart):
    ducker.duck()
    server.open()
    server.set_by_user("2", 0.6)  # between ducked and original
    server.arm(2, die)
    with pytest.raises(HubDied):
        ducker.restore()
    restart()
    return {"1": 0.8, "2": 0.6}


def the_user_changes_then_the_restore_cannot_list_again(ducker, server, restart):
    server.open()
    ducker.duck()
    server.set_by_user("2", 0.6)
    server.fail_listing(1)  # the second listing
    ducker.restore()
    ducker.restore()
    return {"1": 0.8, "2": 0.6}


def a_stream_opens_while_a_leftover_is_put_back(ducker, server, restart):
    ducker.duck()
    server.arm(2, die)
    with pytest.raises(HubDied):
        ducker.restore()  # leaves a part-faded level for the next stream
    server.arm(0, lambda s: s.open())
    restart()
    return {"1": 0.8, "2": 0.8}


def a_quiet_stream_opens_during_the_fade_down(ducker, server, restart):
    server.open()
    server.set_by_user("2", 0.05)  # far below the ducked 0.2, and fading up to it
    server.arm(2, lambda s: s.open())
    ducker.duck()
    assert server.streams == pytest.approx({"1": 0.2, "2": 0.2, "3": 0.2})
    ducker.restore()
    return {"1": 0.8, "2": 0.05, "3": 0.8}


@pytest.mark.parametrize(
    "sequence",
    [
        the_user_changes_then_the_hub_dies_fading_back,
        the_user_changes_then_the_restore_cannot_list_again,
        user_changes_during_speech,
        user_changes_between_two_ducks,
        a_stream_opens_during_the_fade_down,
        a_stream_opens_during_the_fade_back,
        a_stream_closes_during_the_fade_back,
        the_hub_dies_while_ducking_a_late_stream,
        a_stream_opens_while_a_leftover_is_put_back,
        a_quiet_stream_opens_during_the_fade_down,
    ],
)
def test_speech_leaves_every_stream_at_its_own_or_the_users_level(
    sound_server, make_ducker, sequence
):
    sound_server.open()
    expected = sequence(make_ducker(), sound_server, make_ducker)
    assert sound_server.streams == pytest.approx(expected)
