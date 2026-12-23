"""POST /api/tools/<tool>/chat reaches main tagged with the page it came from."""

import asyncio


async def test_page_chat_reaches_main_tagged_with_the_tool(pages):
    console = pages.console
    queue = console.services.events.subscribe()

    response = await pages.post("/api/tools/analysis-chamber/chat", {"text": "how is run 3?"})

    body = await response.json()
    name, message = await asyncio.wait_for(queue.get(), 2)
    for _ in range(200):  # the send is delivered in the background
        if any(op == "send" for op, _ in console.daemon.requests):
            break
        await asyncio.sleep(0.01)
    prompt = next(args["prompt"] for op, args in console.daemon.requests if op == "send")
    assert response.status == 202 and message["id"] == body["id"]
    assert (name, message["via"]) == ("message", "page:analysis-chamber")
    assert prompt.startswith("[Signal console, from the analysis-chamber page] ")
    assert prompt.endswith("how is run 3?")
