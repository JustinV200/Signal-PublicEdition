# daemon.room_text

Who gets marked by room text, and what an unmarked reader doesn't see. The mark itself is `daemon/room_mark/`.

- `rules.py`: `incoming_mark` (what a delivery gives its target: `room_text` named, else a marked `sender`, else for a new agent a marked main), `read_mark` (`status` with `read_room_text` marks its reader), `refuse_to_main` (a marked agent can't write to an unmarked main).
- **Senders with no record** (`sender_mark`): `outside` (a Claude session the daemon didn't start) stands for a live adopted agent that is marked, for writing only, so while one is live every outside session's messages mark and can't reach an unmarked main. An agent id with no record (removed, or never known) counts as marked, room unknown. `list_live` also hides a conversation remembered as marked whose record is gone.
- `table.py`: `RoomTable`, a mixin of `AgentTable`: `set_room_mark` (a live agent) and `admit` (one about to launch). Both save before anything is delivered, shown or launched, and refuse when the save fails.
- `withhold.py`: `withhold(sessions, sender, reply)`, run by `dispatch.py` on every reply to a request that names a `sender`. A hidden agent's row keeps only `SAFE_KEYS` (and, when it was marked after its birth, its name and folder), plus `withheld`. A key nobody listed is dropped. An outside session is always withheld from.

## Contract for every reader of `room_mark`

For the console, phone, scheduler, the desktop tool and any later one.

- **Unmarked** means one thing only: the reply has the key `room_mark` and its value is exactly `null`.
- **Everything else is "marked or can't tell"**: no key (an older daemon), an unknown `cause`, a wrong type, an error reply, no reply, or no such agent. Never show or treat it as unmarked.
- The desktop tool refuses anything but unmarked, `unknown_history` included.
- Whoever hides text may also show it for the exact cause `unknown_history`, and for nothing else.
- The console and phone show an unknown case as "Marked, or Signal can't tell".

## Known limits

- Room text the owner copies and pastes isn't noticed. The confirm window reminds them.
- An agent with a shell can call the daemon itself and leave out or forge `sender` (the same gap the spec accepts for a forged `SIGNAL_AGENT_ID`). It can also click a window, as `packages/confirm/README.md` says.
- **A caller that names nobody is treated as the console.** It can read everything unhidden (`status`, `tree`, `list`, the event stream) without being marked, answer approvals and call `owner_start`. The console and an agent's shell are the same Windows user on loopback with the same token, so the daemon can't tell them apart. What still holds: `owner_start` needs the owner's click on a window that shows the whole text.
- **Text that still reaches main without a mark:**
  - **The brief** (`mcp__brief__*`): entries from rooms, entries a marked manager logged, and the daemon's own entries with an agent's name or call in them. The largest gap; a follow-up unit covers it.
  - **Read, Glob and Grep:** handoff docs, transcripts, room folders, and any file or commit a marked agent wrote.
  - **`list_sessions`:** the first prompt, title and folder of past sessions.
  - **`schedule_list`:** the name and text of agents' own waits.
  - **The whiteboard's task grid:** drawn from the console's task list, with each manager's name and next step.
  - **Main's own subagents:** they have a shell, and their answer goes straight to main.
  - **Outside sources:** a mail, text, web page, GitHub item or watched file that holds copied room text.
  - What the owner types, pastes or says to main.
- **The rooms tools `room_list`, `intent_start` and `wip_peers` mark nobody:** they give back member names, task lines (up to 200 characters) and file paths (up to 400 characters each from an intent; up to 200 per member and repo, any length, from `wip_peers`). Reading a member's work with `git show` or `git diff`, as `wip_peers` suggests, isn't noticed either.
- **A room skill's description** is in every session's prompt. That marks nobody; the owner saw it when approving the skill.
- **Renaming:** only the `update_agent` op changes a name or the current task after the start, and no agent tool, CLI command or console page calls it. An agent with a shell could, as above, and `name_is_room_text` wouldn't notice. A tool that offers it later must refuse a marked `sender`.
- **A room skill read another way** (Bash, Grep, a copy without its marker), or installed before the marker existed, isn't noticed.
- **Conversations from before the mark:** a manager removed before then has no entry, so reopening it gives `unknown_history`.
- **A rollback** to a version without the mark drops both maps when it saves. Agents still listed keep a spreading mark through `room_origin` (the cause is lost); `unknown_history`, the mark of a removed manager and open `needs_owner` flags are lost.
- A conversation of ours that someone went on with in VS Code and then reopened here counts as ours, whatever it read there.
- A marked agent's message to another **manager** marks that manager.
- For managers also: `rooms` or `sessions` run in a shell without `SIGNAL_AGENT_ID`, and Claude Code's own `SendMessage`.
- A schedule can't start an unmarked manager while main is marked.
- A marked adopted agent that was removed (`remove_agent`) while its session is still open has no record, so its `outside` calls mark nobody. A stopped one, or one from before a restart, still counts while Claude's registry shows it open.
- The scheduler's MCP server records every item as made by `main`. A marked session that isn't main but has that server (one of your own, adopted) can schedule a message that arrives unmarked.
