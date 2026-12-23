"""The subagent log reader: lookup by tool call id, paging on line boundaries, entry shapes."""

import json
from pathlib import Path

import pytest

from claude_sessions.repos.subagent_log import PAGE_BYTES, find_subagent_log, read_page
from claude_sessions.repos.subagent_log.entries import entries_of

SESSION = "11111111-aaaa"


def line(kind: str, content, ts: str = "t") -> str:
    return json.dumps({"type": kind, "timestamp": ts, "message": {"content": content}}) + "\n"


def make_log(tmp_path: Path, lines: list[str], tool_use_id: str = "toolu_1") -> Path:
    folder = tmp_path / "C--repo" / SESSION / "subagents"
    folder.mkdir(parents=True)
    meta = {"agentType": "general-purpose", "toolUseId": tool_use_id, "description": "dig"}
    (folder / "agent-a1.meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (folder / "agent-a1.jsonl").write_text("".join(lines), encoding="utf-8")
    return tmp_path


def test_find_matches_tool_use_id_and_refuses_bad_ids(tmp_path: Path) -> None:
    projects = make_log(tmp_path, [line("user", "go")])

    assert find_subagent_log(SESSION, "toolu_1", projects).kind == "general-purpose"
    assert find_subagent_log(SESSION, "toolu_other", projects) is None
    for bad in ("../x", "a/b", ""):
        assert find_subagent_log(SESSION, bad, projects) is None
        assert find_subagent_log(bad, "toolu_1", projects) is None


def big_log() -> list[str]:
    body = "x" * 1000
    return [line("user", "the prompt")] + [
        line("assistant", [{"type": "text", "text": f"{n} {body}"}]) for n in range(400)
    ]


def test_default_page_pins_prompt_and_reads_the_tail(tmp_path: Path) -> None:
    log = find_subagent_log(SESSION, "toolu_1", make_log(tmp_path, big_log()))

    page = read_page(log)

    assert page["prompt"]["text"] == "the prompt"
    assert page["has_earlier"] is True
    assert page["end"] == page["size"]
    assert page["entries"][-1]["text"].startswith("399 ")
    assert all(entry["kind"] != "prompt" for entry in page["entries"])
    assert page["end"] - page["start"] <= PAGE_BYTES


def test_after_skips_a_partial_last_line_and_before_pages_back(tmp_path: Path) -> None:
    lines = big_log()
    log = find_subagent_log(SESSION, "toolu_1", make_log(tmp_path, lines))
    first = read_page(log, after=len(lines[0]))
    assert first["entries"][0]["text"].startswith("0 ")
    assert first["end"] < first["start"] + PAGE_BYTES + 1  # The cut line wasn't consumed.
    # Appending half a line is ignored until it is whole.
    with log.path.open("a", encoding="utf-8") as stream:
        stream.write('{"type": "assistant", "mess')
    tail = read_page(log)
    assert tail["end"] == tail["size"] - len('{"type": "assistant", "mess')

    earlier = read_page(log, before=tail["start"])

    assert earlier["end"] == tail["start"]
    assert earlier["entries"][-1]["offset"] < tail["start"]
    with pytest.raises(ValueError, match="replaced"):
        read_page(log, after=tail["size"] + 1)
    with pytest.raises(ValueError):
        read_page(log, after=1, before=2)


def test_entries_shapes_and_cuts() -> None:
    result = [{"type": "text", "text": "a\nb"}, {"type": "image"}]
    record = json.loads(
        line(
            "user",
            [{"type": "tool_result", "tool_use_id": "t", "is_error": True, "content": result}],
        )
    )
    (entry,) = entries_of(record, 7)
    assert (entry["text"], entry["is_error"], entry["offset"]) == ("a\nb\n[image]", True, 7)

    long = "a\n" * 5000
    (text,) = entries_of(json.loads(line("assistant", [{"type": "text", "text": long}])), 0)
    assert text["text"].startswith("a\na\n") and "more characters not shown" in text["text"]
    thinking = line("assistant", [{"type": "thinking", "thinking": "hm"}])
    assert entries_of(json.loads(thinking), 0) == []


def test_paging_back_passes_a_line_bigger_than_a_page(tmp_path: Path) -> None:
    huge = line("assistant", [{"type": "text", "text": "h" * (PAGE_BYTES + 5000)}])
    # A huge final line, then a huge line followed by a normal one.
    final = find_subagent_log(SESSION, "toolu_1", make_log(tmp_path, [line("user", "p"), huge]))
    page = read_page(final)
    first_end = final.path.read_bytes().index(b"\n") + 1
    assert (page["start"], page["has_earlier"]) == (first_end, False)
    assert page["entries"][0]["text"].startswith("hhh")

    other = tmp_path / "two"
    other.mkdir()
    mixed = find_subagent_log(
        SESSION,
        "toolu_1",
        make_log(
            other, [line("user", "p"), huge, line("assistant", [{"type": "text", "text": "z"}])]
        ),
    )
    tail = read_page(mixed)
    assert tail["entries"][-1]["text"] == "z" and tail["has_earlier"] is True
    earlier = read_page(mixed, before=tail["start"])
    assert earlier["end"] == tail["start"] and earlier["entries"][0]["text"].startswith("hhh")
    assert earlier["has_earlier"] is False
