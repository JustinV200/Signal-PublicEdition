"""The chat cache: writes only on change, and never through a link."""

import dataclasses
import json
import os

import pytest
from fakes.content_room import NODE, pub
from fakes.files_room import make_dir_link

from signal_rooms.chat import ChatCache, RoomChat, ask_fields
from signal_rooms.chat import cache as cache_module


def test_writes_only_on_change(chat_env, monkeypatch):
    env, cache, room = chat_env, ChatCache(), chat_env.entry.room_id
    writes = []
    real = cache_module.write_text_atomic

    def counting(path, text, owner_only=True):
        writes.append(path.name)
        real(path, text, owner_only=owner_only)

    monkeypatch.setattr(cache_module, "write_text_atomic", counting)
    env.chat.send(room, "first")
    cache.refresh(env.entry, env.chat)
    cache.refresh(env.entry, env.chat)
    assert writes == ["chat.md"]
    env.chat.send(room, "second")
    cache.refresh(env.entry, env.chat)
    assert writes == ["chat.md", "chat.md"]
    assert "> second" in (env.folder / "chat.md").read_text(encoding="utf-8")
    assert not (env.folder / "agent.md").exists()
    (env.folder / "agent.md").write_text("mine", encoding="utf-8")
    env.chat.send(room, "third")
    cache.refresh(env.entry, env.chat)
    # An existing agent.md is kept until the next rebuild (agent items change or the daemon
    # restarts); never deleted.
    assert (env.folder / "agent.md").read_text(encoding="utf-8") == "mine"


def test_replaces_planted_link(chat_env, tmp_path):
    env, outside = chat_env, tmp_path / "outside.txt"
    outside.write_text("keep", encoding="utf-8")
    env.chat.send(env.entry.room_id, "hello")
    # A linked room folder gets nothing written into it.
    target, linked = tmp_path / "target", tmp_path / "linked"
    target.mkdir()
    make_dir_link(target, linked)
    ChatCache().refresh(dataclasses.replace(env.entry, folder=str(linked)), env.chat)
    assert list(target.iterdir()) == []
    # A planted chat.md link is replaced by a regular file, not followed.
    try:
        os.symlink(outside, env.folder / "chat.md")
    except OSError:
        try:  # a hard link needs no privilege; os.replace must swap it, not write through it
            os.link(outside, env.folder / "chat.md")
        except OSError:
            pytest.skip("can't make a link here")
    ChatCache().refresh(env.entry, env.chat)
    assert outside.read_text(encoding="utf-8") == "keep"
    assert not (env.folder / "chat.md").is_symlink()
    assert "> hello" in (env.folder / "chat.md").read_text(encoding="utf-8")
    # A linked log folder gets no archive written through it.
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    make_dir_link(elsewhere, env.folder / "log")
    ChatCache().refresh(env.entry, _ask_then_clear(env))
    assert list(elsewhere.iterdir()) == []


def _ask_then_clear(env) -> RoomChat:
    """Post one ask and Clear it; returns a RoomChat that sees the room's Clears."""
    owner = env.chat.own_key
    env.content.post(env.entry.room_id, "agent", ask_fields("old question", owner))
    env.room.clear()
    return RoomChat(
        env.chat._content, env.chat._state_dir, owner, lambda room_id: env.room.open_room()
    )


def test_clear_archives_the_old_thread_locally(chat_env):
    env, cache = chat_env, ChatCache()
    (env.folder / "agent.md").write_text("old", encoding="utf-8")
    chat = _ask_then_clear(env)
    cache.refresh(env.entry, chat)
    (archive,) = (env.folder / "log" / "archive").glob("*.md")
    assert archive.name == f"agent-{env.room.head[:12]}.md"
    assert "> old question" in archive.read_text(encoding="utf-8")
    assert "old question" not in (env.folder / "agent.md").read_text(encoding="utf-8")
    assert "cleared the room agent's" in (env.folder / "chat.md").read_text(encoding="utf-8")
    # A record written before order_n and placed_ts still loads, so its page is rebuilt.
    record = archive.with_suffix(".json")
    old = json.loads(record.read_text(encoding="utf-8"))
    for message in old:
        del message["order_n"], message["placed_ts"]
    record.write_text(json.dumps(old), encoding="utf-8")
    archive.unlink()
    ChatCache().refresh(env.entry, chat)
    assert "> old question" in archive.read_text(encoding="utf-8")


def test_archive_keeps_what_it_holds_across_a_mode_dip_and_restart(chat_env):
    env, room = chat_env, chat_env.entry.room_id
    env.room.join(env.room.a)  # admitted at full_trust, the mode it confirmed: no opt_in yet
    old_head, owner = env.room.head, env.chat.own_key
    for text in ("one", "two"):
        env.content.post(room, "agent", ask_fields(text, owner))
    env.room.clear()
    chat = RoomChat(env.chat._content, env.chat._state_dir, owner, lambda _: env.room.open_room())

    def archived(cache: ChatCache) -> list[str]:
        env.items.recheck(env.room.view())
        cache.refresh(env.entry, chat)
        (path,) = (env.folder / "log" / "archive").glob("*.md")
        return [x for x in path.read_text(encoding="utf-8").splitlines() if x.startswith("> ")]

    assert archived(ChatCache()) == ["> one", "> two"]
    for mode in ("chat_only", "full_trust"):  # the dip strips the agent items' fields
        env.room.set_mode(mode)
        assert archived(ChatCache()) == ["> one", "> two"]
    env.room.opt_in(env.room.a, "full_trust")  # the dip reset it
    restarted = ChatCache()
    # An ask signed before the Clear by a member who was offline syncs now.
    fields = {"kind": "ask", "text": "late", "runner": pub(env.room.owner)}
    late = env.room.item(env.room.a, 1, None, "agent", old_head, NODE, **fields)
    env.items.receive(env.room.bundle(late), env.room.view())
    assert sorted(archived(restarted)) == ["> late", "> one", "> two"]
    assert sorted(archived(ChatCache())) == ["> late", "> one", "> two"]


@pytest.mark.parametrize(
    "damage",
    [lambda text: text[: len(text) // 2], lambda text: text.replace('"author": "', '"author": "?')],
    ids=["half-a-file", "non-hex-author"],
)
def test_a_damaged_record_is_left_alone_and_later_stretches_still_archive(chat_env, damage):
    env, cache = chat_env, ChatCache()
    chat = _ask_then_clear(env)
    cache.refresh(env.entry, chat)
    archive = env.folder / "log" / "archive"
    (record,) = archive.glob("*.json")
    page = record.with_suffix(".md")
    record.write_text(damage(record.read_text(encoding="utf-8")), encoding="utf-8")
    before = (record.read_bytes(), page.read_bytes())
    env.content.post(env.entry.room_id, "agent", ask_fields("new question", env.chat.own_key))
    env.room.clear()
    ChatCache().refresh(env.entry, chat)
    assert (record.read_bytes(), page.read_bytes()) == before
    (second,) = (p for p in archive.glob("*.md") if p != page)
    assert "> new question" in second.read_text(encoding="utf-8")
