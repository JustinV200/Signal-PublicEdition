# events/sources

One pure function per concern, `RoomFacts -> list[Found]`; the store drops what it has seen.
`gather` builds the facts for one room. `RoomMemory` is what the sources keep between passes.

## Overlap checking: what always holds

Members choose how many intents they post and how costly their paths are, and one worker serves
every room. `intent_index.py` keeps these true:

1. **Path lists are read once.** Each item's cheap fields are read once while the item exists. Its
   paths are parsed only when it is one of its author's `MAX_INTENTS_PER_AUTHOR` newest active
   intents on a repo and branch where we have an active one too, and that result is kept while it
   stays one of them.
2. **Each pair is compared once**, whatever the answer; the answer is kept while both stay in
   that set. So a pass with nothing new parses and compares nothing.
3. **A pass is bounded per member, not by how much is waiting.** A member gets
   `PATH_CHARS_PER_PASS` characters of paths parsed per pass (always at least one intent), newest
   first. What is left sets `behind`, and the next tick carries on. The budget is per member, so
   one member's flood never delays another's intents.
4. **Memory is bounded**: a few short fields per stored item, and paths and answers only for the
   newest intents above.

Answers are kept rather than "done" marks, so an overlap is offered on every pass until the store
has it: a failed write loses nothing. After a restart the pairs are worked out once more and the
store drops the known ones.

Public API: `SOURCES`, `RoomFacts`, `RoomMemory`, `accepted_items`, `gather`, `room_warnings`,
`conflict_rows`.
Depends on: `chat`, `code`, `files`, `log`, `sync`, `events.model`, `events.names`, `events.store`
(`gather` reads what was already reported).
