# daemon.named

The managers the owner set up by name (`claude_sessions.named`): a lasting agent each, that the owner opens, talks to and switches by name. `SessionRecord.named` holds the setup's id.

- `open_named(manager, name, mark)` (`open.py`): the setup's agent, made (stopped, no process) when it has none. `find_opened(manager, name)` never makes one. `NamedRefused.code` is `not_set_up`, `not_opened` or `needs_new_chat`.
- `wake(manager, session, prompt)` (`wake.py`): `SessionManager.send` to one that isn't running starts it again on its own conversation. `is_unsaved(record)`: that conversation was never saved, so it starts under the same id instead of being resumed (`launch_unsaved`). When there was one and its transcript is gone, a `note` in its chat says so.
- `named_models(manager, name)` (`models.py`), `switch_named(manager, name, model, new_chat)` (`switch.py`): the ordinary menu and switch, which also work while it is stopped. A stopped one can't move to another source with its chat, since no model is there to write notes; `new_chat` stops it, forgets the conversation (the old transcript stays on disk) and starts nothing. To Claude from another source it is refused while Claude is used up, as the ordinary switch is.
- `old_chat.py`: what a new chat ends too: its helpers, waits and pending reloads. `refuse_old_text` (in `SessionManager.send`) refuses what Signal still had on its way for the old chat, since the new one may run on another source; the owner's own messages (`[Signal console] ...`) always go through. The waits are over at once, and their scheduler items are deleted in the background. `session.chat_count` tells the chats apart.

What must always hold, and where:

1. **One agent per setup:** `open_named` has no await between looking and storing.
2. **Its owner's instructions at every start:** `ManagedSession.launch` reads them (`session/named_launch.py`) and refuses when the file can't be read. A deleted setup starts without them. Whatever stops a live one asks `refuse_unstartable` or `settings_refusal` first, so a damaged file, or instructions too long for Windows' command line, never costs a running agent. The length is asked of the model it is about to start on: a local one has no such limit. Only a switch going back to the old model may use the words read last, or the ones it ran with when the new ones are too long for it.
3. **Changed instructions** reach an idle one, or one whose last turn failed, with its next message, by a reload. A busy one finishes first. Nothing is stored: each send compares.
4. **It never moves to another source by itself:** `daemon.fallback` leaves it alone.
5. **It lasts:** no auto-close, and it stays in `agents.json` past the cap.
6. **Only the owner** opens, switches, clears or removes one: those ops refuse a `sender`. Agents can still message or stop it, as any manager, but `refuse_command` (`commands.py`, asked by `send`, `stop_and_send` and `resume`) refuses an agent's text that starts with "/", which Claude Code would run as a command.
7. **One thing at a time:** sends, starts, reloads and switches hold `session.one_at_a_time`. Its holder can take it again, because a send that wakes it goes through `resume`. `stop`, `interrupt` and `remove` don't wait for it, so they always work, and win: one pressed while a message or Restart is starting it, or waits its turn (`session.stop_presses`) means nothing starts and the message or Restart is refused.
8. **No process after the daemon began to stop:** `launch` refuses once `AgentTable.is_closing` is set. That holds for every agent.

The ops are in `ipc/ops/owner/`. Depends on `daemon.session`, `daemon.lifecycle`, `daemon.context`, `daemon.private` (the folder check), `named`, `models` and `repos`.
