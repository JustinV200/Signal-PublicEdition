# rooms/said

How other people's words are drawn in a room. Members write this text and may lie, so it must never pass for someone else or for Signal.

Public API (`index.ts`): `SaidRun` (a run of one author's messages with its head), `NoteLine` (compact, clear, stop, skip, a null answer), `SaidName` (key, then name), `shownAt`, `saidWhen`, `FormatBudget` and `newFormatBudget`.

Rules any change keeps:

- Everything a member or agent wrote, but names, is inside an element marked `data-words` (`PlainWords`, `ReplyWords`). Console words, times, keys and names are outside it.
- A person is drawn only by `SaidName`, and the console's words come before them. Each head line is its own block.
- Plain text is a text node through `proseText`; a reply goes through `OutsideMarkdown`. Nothing from anyone's text links, loads or can be pressed.
- A long text folds (`foldAt`), cut before it is parsed. A reply is plain text past 8,000 characters or once the thread's formatting budget is spent.
- Every message and note carries `data-hash` and ends with `data-end`; `rooms/thread` needs both. What unfolds uses `aria-expanded`.

Depends on `api/rooms`, `markdown`, `ui`, `time` and `rooms/{people,words,look}`.
