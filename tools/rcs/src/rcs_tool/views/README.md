# rcs_tool.views

What an agent or the brief sees of a text.

## Public API

- `conversations_text(conversations)`, `read_text(conversation, messages)`, `search_text(hits, conversation_names)`: the trusted line (`TRUSTED_LINE`), then the view as JSON inside one `<untrusted_sms_content>` frame (`TAG`, via `signal_untrusted.framed`). Every body, name, group name and media type is inside the frame.
- Caps: each text is cut to `MAX_MESSAGE_CHARS` (2,000), and a result past `MAX_RESULT_CHARS` (30,000) drops its oldest records first and says how many. `cap_text(text, n)`.
- `clean_line(text, max_chars)`: one line with every character `signal_brief`'s entry checks reject removed, then cut. Used for brief titles and details.
- `participant_label(participant)`: name, else number, else "unknown".
- `who_label(is_group, participants, person_id, saved_contacts)`: how a brief title or the send log names the other side: a saved contact's name, "an unknown number ending 1234", "an unknown sender", "a group chat" or "a group chat with Sam". Group names are never used.
- `number_digits(text)`, `unknown_number_label(number)`: a number's digits, and an unsaved number masked to "an unknown number ending 1234" (shared with `rcs_tool.send`).
- `frame_texts(data)`: the trusted line and `data` as JSON in the frame.

Times (`time_text(ms)`) are local ISO 8601 with milliseconds, the form `rcs_read`'s `before` takes back. Texted codes are shown as they are.

## Depends on

`rcs_tool.engine` (records), `signal_untrusted`, `signal_brief` (`strip_forbidden`).
