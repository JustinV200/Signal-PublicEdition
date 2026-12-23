# rooms/thread

A room's chat or agent thread: the engine, the rows and the log (U42 part A).

Public API (`index.ts`):

- `useThread(room, thread, unread)` returns `{ view, refresh, showEarlier }`. It reads while mounted and signs out on a 401. `unread` only sizes the first read.
- `ThreadLog` draws a `useThread` handle: the loading, failed and stale states, the rows, `Show earlier`, the pill, and a status line for what arrives.
- `refreshThread(room, thread)`: after your own send, reads the open thread now.

Inside:

- `data/`: `threadStore` (no React) holds one thread; `readQueue` runs one read at a time and holds the delays; `readPages` has the joining and the replacing read; `mergePages` joins pages by hash and place, never by time.
- `rows/`: `logRows` turns messages into runs, notes, unknown lines, the unread line and `Seen by` rows. Words other people wrote are drawn by `rooms/said`.
- `scroll/`: `useLogScroll(ref, { messages, startAt, unread })` returns `{ newCount, toEnd }`. One rule: the reader is following while they are still where the end was at the last look, were at it then or have moved down since (so one the browser clamped onto a shorter log isn't), and nothing was newly unfolded (`settle` looks and remembers, `decideScroll` has the four moves, `measureRows` reads the DOM). It looks after every render and, through `watchLog`, on scroll, on a change of size and on `visibilitychange`. A hidden page or log isn't looked at. Messages carry `kind`: only your `chat` and `ask` count as yours. What the log must give it:
  - every message element carries `data-hash`
  - exactly one child, with `display: flow-root`
  - `overflow-anchor: none` and `tabIndex={0}`
  - a height that never depends on the composer's
  - everything in it that unfolds uses `aria-expanded`; what only opens a popover also has `aria-haspopup`
  - `ref` attached by the render that first has a message
- `read/`: `useReadMarks(ref, { room, thread, messages, unread })` marks the thread read up to the furthest message on screen that isn't yours and has text (`nextMark`), found by `data-end`; `markSender` times the sends.

Depends on `api`, `api/rooms`, `state`, `ui`, `scroll` (`NewPill`), `markdown` (`proseText`) and, inside rooms, `said`, `parts`, `live` and `words`.
