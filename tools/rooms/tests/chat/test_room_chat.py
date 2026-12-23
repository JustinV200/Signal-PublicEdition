"""RoomChat: a send comes back in the thread, and refusals burn nothing."""

import time

import pytest

from signal_rooms.chat import ChatError


def test_send_then_thread(chat_env):
    env = chat_env
    record = env.chat.send(env.entry.room_id, "line one\r\nline two")
    thread = env.chat.thread(env.entry.room_id, "chat")
    assert [(m.hash, m.text) for m in thread.messages] == [(record.hash, "line one\nline two")]
    shown = env.chat.message_json(thread.messages[0], env.chat.labels())
    assert shown["mine"] is True and shown["kind"] == "chat" and shown["mentions_me"] is False
    assert shown["placed_ts"] is None

    def placed_ts():
        (message,) = env.chat.thread(env.entry.room_id, "chat").messages
        return env.chat.message_json(message, env.chat.labels())["placed_ts"]

    env.clock.back = time.time() - 100  # this PC now says 1970, long before the line's time
    assert 100 <= placed_ts() < 200
    env.clock.back = 0
    assert placed_ts() is None
    assert env.chat.thread(env.entry.room_id, "agent").messages == ()


@pytest.mark.parametrize("why", ["no room", "no content", "blank", "cannot post"])
def test_send_refusals_burn_nothing(chat_env, why):
    env, room, text = chat_env, chat_env.entry.room_id, "hi"
    if why == "no room":
        room = "ef" * 32
    elif why == "no content":
        env.chat._content = lambda: None
    elif why == "blank":
        text = "  "
    else:
        env.content.can_post = lambda *args: False
    before = (env.content.accepted(room, "chat"), env.items.store.heads())
    with pytest.raises(ChatError):
        env.chat.send(room, text)
    assert (env.content.accepted(room, "chat"), env.items.store.heads()) == before


def test_since_clear(chat_env):
    env, room_id = chat_env, chat_env.entry.room_id
    env.chat.send(room_id, "before")
    env.room.clear()
    env.chat.send(room_id, "after")
    env.content.post(room_id, "compact", {})
    lines = env.chat.since_clear(room_id)
    assert [(m.kind, m.text) for m in lines] == [("chat", "after"), ("compact", None)]
    assert [m.kind for m in env.chat.thread(room_id, "chat").messages].count("clear") == 1
