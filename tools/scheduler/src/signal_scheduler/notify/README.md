# notify

Tells the owner something by phone, voice or brief (spec 7.18), through other tools' CLIs.

- `send_notice(channels, text, run_tool) -> list[Delivery]`: one `Delivery(channel, is_delivered, words)` per channel.
  - phone: `rcs notify --source scheduler -- TEXT`. rcs holds texts in quiet hours and writes them to the brief itself.
  - voice: `audiohub notify --source scheduler -- TEXT`. The hub drops a note while the owner is asleep or away and exits 1 with `dropped: the owner is asleep` / `dropped: the owner is away`. The scheduler reroutes only those: away goes by phone, asleep goes to the brief, and not at all if that channel is already in the list.
  - brief: `brief log --source scheduler -- heads_up TITLE` (title cut to 140 characters, the whole text as `--detail` when longer; control characters become spaces).
- A tool that can't start, times out or exits non-zero gives an undelivered `Delivery` with the reason in words; nothing raises.

Depends on: `client` (`run_tool`).
