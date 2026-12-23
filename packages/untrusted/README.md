# signal_untrusted (packages/untrusted)

The frame Signal tools put outside text in (plan lines, mail, brief entries) before a model reads it. A fixed trusted line says what the data is, then the data follows as JSON inside one `<untrusted_..._content>` tag pair, with every `<` escaped so the text can't close the frame or open a look-alike tag.

It also escapes what Claude Code expands in a prompt by itself, before any tool call and so past every tool hook: `@` (`@path` attaches a local file or folder listing, `@server:resource` an MCP resource, `@agent-x` a subagent request) and the words `ultrathink` and `ultracode` (more effort). The JSON still parses to the same text. This covers only text inside the JSON: outside text put anywhere else in a prompt is still expanded unless it goes through `escape_triggers`. A session whose prompts are all outside text should also set the Agent SDK's `verbatim_prompts=True`, which turns this expansion off for every prompt, `/compact` and `/clear` included.

Generalised from the whiteboard's `plan_data` helper (`tools/whiteboard/src/whiteboard/todo/plan_frame.py`). The whiteboard should switch to this package once its TODO-view round is committed: `plan_data(data)` is `framed(PLAN_DATA_NOTE, data, "untrusted_plan_content")`.

## Public API (`from signal_untrusted import ...`)

- `escape_triggers(text) -> str`: plain text with only those prompt triggers escaped (`@` as `\u0040`), for outside text that isn't framed.
- `safe_json(data) -> str`: one line of JSON with every `<` and prompt trigger escaped (and, as json.dumps does, every non-ASCII and control character), for data that must sit outside a frame, like the brief's undo action.
- `frame(data, tag) -> str`: `<tag>JSON</tag>` on one line. Raises `ValueError` for a tag not matching `TAG_PATTERN` (`untrusted_<name>_content`).
- `framed(trusted_line, data, tag) -> str`: the trusted line, a newline, then the frame. Raises `ValueError` if the trusted line has a line break.

## Depends on

The standard library only (json). Add it with `uv add --editable ../../packages/untrusted`.

## Tests

`uv run --frozen --no-sync pytest`
