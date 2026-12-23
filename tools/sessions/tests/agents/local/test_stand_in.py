"""The stand-in server later units drive a real agent with: its chat stream."""

import json
import urllib.request

from support.openai_server import Call, StandIn


def _chat(url: str, messages: list[dict]) -> list[dict]:
    body = json.dumps({"model": "m", "stream": True, "messages": messages}).encode()
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(f"{url}/v1/chat/completions", body, timeout=5) as reply:
        lines = reply.read().decode().split("\n\n")
    return [
        json.loads(line.removeprefix("data: "))["choices"][0]
        for line in lines
        if line.startswith("data: {") and '"choices": []' not in line
    ]


def test_streams_the_scripted_reply_and_records_the_request() -> None:
    script = {"hello": "hi there", "look": Call("read", {"path": "a"})}
    with StandIn(["m"], script) as server:
        text = _chat(server.url, [{"role": "user", "content": [{"text": "hello"}]}])
        call = _chat(server.url, [{"role": "user", "content": "look"}])
        after = _chat(server.url, [{"role": "user", "content": "look"}, {"role": "tool"}])

    assert "".join(choice["delta"].get("content", "") for choice in text) == "hi there"
    function = call[0]["delta"]["tool_calls"][0]["function"]
    assert (function["name"], json.loads(function["arguments"])) == ("read", {"path": "a"})
    assert call[-1]["finish_reason"] == "tool_calls"
    assert after[0]["delta"]["content"] == "Done."  # Not the same call again, for ever.
    assert [path for path, _ in server.requests] == ["/v1/chat/completions"] * 3
