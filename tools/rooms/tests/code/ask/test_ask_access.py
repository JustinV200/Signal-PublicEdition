"""Who may ask, and who may read an answer: through the real rpc frames."""

import threading

import pytest

from signal_rooms.code.ask import AskError, fetch_answer, send_question


def _ask(w, who="a"):
    return send_question(w.cluster[who].engine, w.room, w.key["b"], "what changed?", None)


def _other_member(w):
    ask_id = _ask(w)
    w.service.run_next(threading.Event())
    mine = fetch_answer(w.cluster["a"].engine, w.room, w.key["b"], ask_id)
    theirs = fetch_answer(w.cluster["c"].engine, w.room, w.key["b"], ask_id)
    assert (mine["state"], mine["text"]) == ("done", "Some files aren't shared.\nthe answer")
    assert (theirs["state"], theirs["text"]) == ("unknown", "")


@pytest.mark.parametrize("case", ["other member", "kicked while queued", "second unfinished"])
def test_access(world, case):
    w = world()
    if case == "other member":
        _other_member(w)
    elif case == "kicked while queued":
        ask_id = send_question(w.cluster["c"].engine, w.room, w.key["b"], "q", None)
        w.cluster.log.kick(w.cluster["a"].signer, w.cluster["c"].signer)
        w.cluster.feed("b")
        w.service.run_next(threading.Event())
        outcome = w.service.result(w.room, w.key["c"], ask_id)
        assert outcome.error == "sharing is off for you now"
        assert not w.sessions.starts
    else:
        _ask(w)
        with pytest.raises(AskError, match="too many questions"):
            _ask(w)


def test_a_chat_only_member_is_refused(world):
    w = world("chat_only")
    with pytest.raises(AskError, match="not allowed in this mode"):
        _ask(w)
