# daemon.throttled_mode

Throttled mode is for when the owner needs the PC for something else: only a few agents work at once, and the others wait their turn. It is off by default.

- `ThrottledMode(path)`: the switch and its one setting, `agents` (how many may work at once, 1 to `MAX_AGENTS`, `DEFAULT_AGENTS` at first), saved to `.state/throttled-mode.json`, and the line of agents waiting for a place.
  - `set(is_on, agents)` changes either or both at once. It never stops a running turn: agents finish what they are doing and their next turn waits. Turning it off starts everyone who waits.
  - `view()` returns `{on, agents, working, waiting}`.
  - Sessions call `follow` on every state change, `may_start` before a turn and `hold` to wait (`daemon.session`, `turns.py`). Agents start in the order they came. One with more prompts queued goes to the back of the line after each turn.
- **Counted:** managers, including sessions resumed here. **Not counted and never held:** main, so it always answers the owner; sessions still open in VS Code or a terminal, which Signal doesn't start; and rooms' runs, which have their own limit; Signal's own helpers; and the turns of a switch of models.
- An agent waiting for an approval or an answer gives its place away, since it isn't working. When the answer comes it goes on at once, so for a moment one more than the setting may work.
- A turn the agent starts by itself (a background agent finished) counts, but can't be held.
- A prompt that waits is queued like one sent to a busy agent: `send` says `queued: true`, and the agent's `waits_turn` is true. A queued prompt is lost if the daemon stops, as always, except those of a manager still waiting for its first turn: they are saved until that turn begins (`daemon/session/README.md`).
- A manager that starts up while others work joins the line only once its program is up, so a place is never used on one that can't take a prompt yet.
- **Polling holds it up:** an agent that keeps checking on a waiting manager inside one turn keeps its own place, so with few places the other one may never start. End the turn and use `wait_for` instead.

The `throttled_mode` op and `sessions throttled-mode` read and set it. Depends on nothing else in the daemon.
