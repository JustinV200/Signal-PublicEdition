# daemon.context

Context management for agents (spec 7.1, 7.2; plan m1-d04).

- `decide_action(role, ctx_pct, compaction_count, settings) -> ContextAction` (`policy.py`): `none`, `compact` or `clear`.
  - Main compacts at `Settings.main_compact_pct` (50). The rules never clear main: it clears itself when it judges a task is done, or the owner presses Clear.
  - A manager (an adopted session too) compacts at `Settings.manager_compact_pct` (60). Once it has compacted `Settings.max_compactions` (2) times, the next compaction becomes a clear.
  - Room roles (`room_agent`, `room_request`) are never compacted or cleared: a run is one turn with a bounded prompt.
  - A clear on a phase change is main's call: it uses the `clear` op.
- `clear_through_handoff(session, bus, path)` (`handoff.py`): asks the agent for a handoff doc as its reply (`HANDOFF_REQUEST`, refdocs/agents/handoff.md's template; main can't use Write), saves it to `path` (`handoff_path(state_dir, agent_id, now)`, under `<state>/handoffs/`; an id that isn't `[A-Za-z0-9_-]+` is refused), clears, sets `last_handoff` once the clear is sent, and sends `resume_prompt(path)`. It returns once the clear's turn ends; that turn end resets `compaction_count` and `ctx_pct` (`session/reader.py`), so a turn still ahead of the clear can't trigger another action. The clear starts a fresh Claude session in the same process, so the agent keeps its id, parent and children. The handoff turn ends without a "finished" note. A failed handoff turn clears and changes nothing. `last_handoff` stays set after the agent talks on; `daemon.lifecycle` decides from the transcript whether a restart still needs it, and knows a not-yet-cleared conversation by `HANDOFF_REQUEST_START`.
- A local model can't read the handoffs folder, so `cleared_prompt(model, path, doc)` gives it the doc's text (`doc_in_prompt`, `notes.py`) and Claude the path. `notes_in_prompt(text, context)` is the one way a doc goes into a prompt (after a clear, a restart or a switch): between `<notes>` tags, cut at 24,000 characters or the context if smaller.
- `ContextKeeper(bus, manager, settings)` (`keeper.py`): the background service (`daemon/background/context.py`) feeds it every bus event.
  - On a `ctx` event it applies the rules. It acts at most once per compaction count (one compact per band), and not while a clear is running. A band opens again when its compact fails, or on a `dropped` event or an `error`/`stopped` state. Agents with `ManagedSession.can_control` false (adopted and still open elsewhere) are skipped.
  - On a `compacted` event, asked for or the agent's own mid-turn compaction, it publishes a `note` in the same turn ("Context compacted (auto): 90,000 to 20,000 tokens").
  - `compact(agent_id)` and `clear(agent_id)` back the `compact` and `clear` ops (`ipc/ops/turns/`). Both refuse an agent that can't be controlled before anything is queued, sent or changed. A clear returns at once with the doc's path; the handoff runs in the background, and a failure becomes a `note`.
- `install_keeper(keeper)` / `running_keeper()`: the service installs its keeper so the ops find it; without one the ops are refused.

Depends on: `config` (thresholds), `daemon.session` (sessions, `Control`, status views), `daemon.events` (the bus). `daemon.manager` for type checking only.
