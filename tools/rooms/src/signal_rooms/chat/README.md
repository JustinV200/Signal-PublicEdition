# chat

Members send plain-text chat lines as signed `chat` items, list the chat and agent threads newest page first, and every install keeps `chat.md` and `agent.md` in each room folder, rendered from the accepted items. Those two files are a local cache: rebuilt from items, never synced (the files scanner skips them), never read back (only a Clear's archive record is).

## Public API (`from signal_rooms.chat import ...`)

- `RoomChat(content, state_dir, own_key, rooms)`: the `chat` component; `rooms(room_id)` gives the `OpenRoom` (for the Clears) or None. `send(room, text)`, `thread(room, "chat"|"agent") -> Thread` (`agent`: only since the last Clear; `chat`: with a note per Clear), `agent_stretches(room) -> (agent thread, [(ClearMark, messages)])`, `since_clear(room)` (the `chat` and `compact` lines signed after the last Clear, what a room agent is shown), `labels()`, `message_json(message, labels)` (`placed_ts`: a number while the line's `ts` is over 60 s ahead of this PC's clock, show it instead of `ts`; else null). The constructor takes an optional `clock`. Errors are `ChatError`; the two reads raise it for a room that isn't open yet, so the chat worker leaves that room's files as they are.
- `ChatCache().refresh(entry, chat)`: rewrite a room's files when their messages change (the chat worker calls it every 2 s).
- `page(thread, before, limit) -> Page(messages, next)`; `next` cursors only walk backwards, so poll the newest page.
- `render_chat`, `render_agent`, `find_mentions`, `sort_key(message)` (a thread's order), `chat_fields`, `ask_fields(text, runner)`, `reply_fields(text, ask, asker)`, `request_fields(ask, to, text)`, `help_fields(request, text)`, `text_problem`, `CUT_NOTE`, `MAX_REQUESTS`, `parse_chat`, `parse_agent`, `agent_parts(output)` (agent output as at most 4 postable reply texts of 24000 bytes, cut ones saying so), `MAX_CHAT_BYTES`, `MAX_AGENT_TEXT_BYTES`, `DEFAULT_PAGE`, `MAX_PAGE`.

## Item fields

- `chat`: exactly `{"text"}`. Text is a str of at most 16384 UTF-8 bytes, not blank, with no control, invisible formatting or Unicode line/paragraph separator (U+2028, U+2029) character except `\n`, `\t` and the two joiners (U+200D, the zero-width joiner, and U+200C, the non-joiner Persian needs). Text of only joiners and spaces counts as blank. The sender turns `\r\n` and `\r` into `\n` and strips outer whitespace; receivers only check.
- `agent` ask: `{"kind": "ask", "text", "runner": <key>}` (author is the asker, chat text rules; `runner` is the member whose machine is to run it).
- `agent` reply: `{"kind": "reply", "text", "ask": <item hash>, "asker": <key>}` (author is the runner, text up to 49152 bytes; U19 splits longer replies).
- `agent` request: `{"kind": "request", "ask": <item hash>, "to": <key>, "text"}`; help:
  `{"kind": "help", "request": <item hash>, "text"}` (text as a reply). A request counts only when
  signed by its ask's `runner`, the first 4 of an ask and never to themselves; a help only when
  signed by the request's `to`, the first of each. A message's `runner` is a request's `to`, and a
  help's `ask` is its request's. Code in `chat/agent/`.
- `agent` stop: `{"kind": "stop", "ask"}`, counted from the ask's author. question:
  `{"kind": "question", "ask", "q", "questions"}`, from the ask's runner, the first 5 of an ask.
  answer: `{"kind": "answer", "question", "answers"}` (`answers` null for skipped), from the
  ask's author. The first of each counts. None has a `text`.
- A reply counts only when we hold the ask, `asker` is the ask's author and the reply's author is the ask's `runner`; otherwise it is skipped, so no member can fake an agent answer.
- `compact` (U19's type): shown in the chat thread as a note from its envelope only; its fields are never parsed here.

Peer fields that break these shapes are skipped and counted (`skipped`). Stubs (no fields held) never show.

Two chat texts can look the same and still differ (joiners, look-alike letters); nothing compares or approves chat by its text.

## Clear

A `clear` log entry ends a stretch of the agent thread. An item belongs to the stretch its signed `head` had reached (never its `ts`), a reply, request or help to its ask's stretch. The chat thread shows a `clear` note (entry time; `aseq` is 2^53-1 minus the log seq, which an honest item's never reaches; only an author who lies about `aseq` or `seq` can collide, and only with their own lines).

## Order

This PC's display order, from `order/` (its README has the rule). A line dated at most 60 s ahead of this PC's clock sorts by its own time; one dated further ahead is placed after what is shown, at this PC's time, and the place is saved. An author's lines never reorder among themselves. Threads sort by `(order_ts, order_n, author, aseq)`; with right clocks honest lines are the same on every install. Each message carries `placed_ts` while its own `ts` is still ahead. Page cursors are local to an install.

### Accepted limits

- **Plain flooding.** 200 honestly dated lines after yours push yours off a 200-line page. The remedy is a kick; no rate limit here.
- **False lines sent while you were away.** Somebody who comes back finds lines dated ahead at the bottom, placed when their PC first read them, even if honest lines were sent after them. 200 false lines sent overnight fill the newest page once for every returning member, late joiner or PC that lost the file. Members who were online see it right, and new lines go below. The honest ones are one page back and count as unread. A kick doesn't remove lines already accepted.
- **Up to a minute.** 200 lines dated 60 s ahead hide new lines for at most 60 s. `SLACK_S` is a local constant.
- **A member's own last minute.** Until 60 s past the time a false-dated line was placed at (that time can itself be up to 60 s ahead, so up to 2 minutes), that member's next lines can still pull it up. Cost: only their own lines move.
- **This PC's clock set back, and another member who once wrote with a slow clock.** Some of that member's shown lines may move up beside the slow-dated one, for good on this install. Other members' lines keep their order.
- **This PC's clock ahead:** the user's own lines sit below others' newer ones until it is fixed. More than a page of them pushes the others' lines off the newest page, though those still count as unread. It can't be told apart from old lines arriving late.
- **This PC's clock behind:** lines caught up on meanwhile stay in the order they arrived. After a set-back, the user's own lines may sit above the last ones for up to a minute.
- **A member whose own clock is hours slow** shows hours up on other installs, but counts as unread.

## Files

`<room folder>/chat.md` and `agent.md`: a header saying the text is untrusted, then each message with a short-fingerprint author line (`K7Q4-MZ2A`, `(you)` for us) and the text quoted line by line with `<` escaped. Written atomically; never through a link or into a linked folder; an existing file is rewritten but never deleted.

`log/archive/agent-<clear hash, 12 hex>.md`: each cleared stretch, written by every install for itself (never synced). It only grows: `agent-<hash>.json` beside it records the messages it holds, late items are added, and one whose fields we no longer hold stays. A damaged record leaves both files as they are.

## Mentions

`@` plus up to 64 word, dot or dash characters, not preceded by a word character or `@`; trailing dots and dashes dropped; deduped by case; at most 32. Both joiners are allowed in text and ignored here: they are dropped before matching. Only "does it mention me" is resolved (`labels()`: our display name without spaces, its first word, fingerprint group 1, groups 1-2).

## Notes for other units

- Framing (U19, U21b, U25): give an agent the thread through `RoomChat.thread` and frame it (`signal_untrusted`). Never point an agent at `chat.md` or `agent.md`.
- U17: receipts are stored as an `(author, aseq)` mark, not keyed on a message's `hash`. Typing is not here.
- U29: use `thread()` with each message's `mentions` and `labels()`.

## Depends on

`content` (types), `files` (`RoomContent`, `is_link_or_reparse`), `sync` (`OpenRoom`, `room_segments`), `identity`, `store`, `checks`, `signing`, `owner_only`, `paths` (in `order/`). The daemon wires it in `daemon/workers/chat.py` and `daemon/api/routes/chat.py`; the CLI in `cli/commands/chat.py`.
