# settings/relay

- `RelaySection.tsx`: relay for members, on (after a question) and off (at once, or `Stop relaying` when unread). Limits aren't built.
- `RelaysLine.tsx`: which relays this PC uses, and `Change`, which focuses `../side`'s Relays heading.
- `relayWords.ts`: the status words.

Depends on `api/rooms`, `rooms`, `ui`, `shared`, `../form` and `../side` (`saved.ts`, the mode words).
