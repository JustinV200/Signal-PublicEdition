# Handing off

For any agent, subagents included, that reaches the context limit in [AGENTS.md](../../AGENTS.md). Stop starting new work and hand off. If you can't see an exact number, estimate conservatively and hand off early rather than late.

## Main and daemon managers

The daemon runs your context. It compacts you, and when you're cleared it asks for your handoff doc (the template below) as your reply, saves it, and starts a fresh session that continues from it. If your process dies, the daemon resumes your conversation (main right away, a manager when it's restarted from the console). It starts you from your latest handoff doc only when it hasn't replied since the clear, or the conversation can't be resumed.

If you reach the limit first, stop starting new work. Main clears itself with `clear_agent`; a manager says in its reply that it needs a clear, and main clears it.

## Subagents and hand-started sessions

1. **Write a handoff doc** at `refdocs/handoffs/<YYYY-MM-DD-HHMM>-<task-slug>.md` from the template below.
2. **Save your state.**
   - *Subagent:* don't commit. Leave your work in the working tree and list every changed file in the handoff doc.
   - *Hand-started session:* commit and push all reviewed, passing work, then commit and push the handoff doc as its own commit, so the successor starts from a clean state.
3. **Get a successor** (same tier or higher). Its first instruction: read `AGENTS.md`, then the handoff doc, then continue the task.
   - *Subagent:* make the handoff doc path your final output. Your manager spawns your successor right away, so results keep flowing back to it.
   - *Hand-started session:* your successor must be a new top-level session. Tell the user the handoff doc's path and the line to start it with: `Read AGENTS.md, then <handoff doc path>, and continue.`
4. **End your turn** and do no further work.

The successor deletes the handoff doc under `refdocs/handoffs/`, and any earlier ones in the same chain, once the task is finished. Committed handoff docs stay in git history.

## Template

```markdown
# Handoff: <task name>

**From:** <agent role / model>   **Date:** <YYYY-MM-DD HH:MM>

## Goal
What the task is and what "done" looks like.

## Done so far
What's finished, with file paths and commit hashes.

## In progress
What was mid-flight when you stopped, and its exact state.

## Next steps
Ordered list of what the successor should do next.

## Decisions and gotchas
Choices made and why, dead ends already tried, anything surprising.

## Key files
Paths the successor should read first.
```
