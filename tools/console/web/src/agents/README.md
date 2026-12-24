# agents

The agent components the desktop page's Chat and the phone page's Chat share (spec 7.1-7.4, 7.16), drawn from the store's agents slice (`state/agents`) and styled only through the theme tokens.

- `tree/`: `AgentTree`, main, then a `Pinned` group and the other managers in the daemon's order (held while the pointer is in the tree), each with its read-only subagents behind an `N subagents` toggle (collapsed by default). A row shows the name and kind, the state in words with its shape (`inactive · idle since today 09:12` with a clock for an inactive manager), an `N new` badge, the task with the percent its agent last reported, the model and cost, and ctx % with a meter. Clicking main or a manager targets it and tells the daemon it was opened. Subagents can't be messaged; Home may make them buttons that open a transcript. See its README.
- `model/`: Home's model button and its panel (why this model, and switching); see its README.
- `useMarkShownRead.ts`: `AgentHead` calls it, so a shown agent's new messages are marked read (debounced 1 s, visible page only).
- `AgentHead.tsx`: the shown agent's name, role, state, ctx %, model (`showModelReason`, the phone: also why it runs on it) and cost; `Clear` while it runs, `Start` for main whenever main isn't running (`start-main`, d07's `ensure_main`), `Restart` for a manager in `error` (with the error in words; a manager's adds that Restart makes a new worktree). A failed control says why.
- `approval/`: the Allow/Deny cards (`ApprovalCard`, one card; `ApprovalList`, every waiting card, whichever agent asked); see its README.
- `mark/`: the room mark on the head, the tree rows and the approval and question cards; see its README.
- `fold/`: `SubagentFold`, the toggle and list of an agent's subagents, shared with the Agents page's manager rows; see its README.
- `agentContext.ts`: what Copy context (`context`) says about an agent and a subagent: right-click on the head, a tree row or a task row, and a button beside an agent's error. A private job's, and that of an agent that may have read a room's text, has none of its words.
- `LiveReplies.tsx`: the shown agent's parts mid-reply as growing markdown, marked `writing…`; the finished message replaces each (`LiveReply` renders one).
- `ThinkingLine.tsx` (props `last`, `agentId`): the radar under a conversation from the owner's send until the first streamed word or reply, `Thinking…` or `Queued: <agent> is busy`; gone on stream, reply or failure. `state`'s `thinkingPhase` holds the rule.
- `StateLabel.tsx` and `stateWords.ts`: a state as a word, a shape and a tone (colour only repeats the word and shape), the inactive look (`activityLook`), and cost in dollars; the error line and the ctx and Clear tooltips.
- `useAgentCall.ts`: a control's request: in flight, and its failure in words; a 401 signs the page out.
- `agents.module.css`: the layout, after the Quiet Desk direction.

Public API: `index.ts` (`AgentTree`, `AgentHead`, `ApprovalCard`, `ApprovalList`, `MarkLine`, `MarkBlock`, `CardMarkNote`, `cardNote`, `SubagentFold`, `LiveReplies`, `ThinkingLine`, `agentContext`, `subagentContext`, `missingMainContext`, `useAgentCall` (the question dialog reuses it); `LiveReply` is imported from its file by the tests). Depends on `api`, `context`, `state`, `markdown`, `rooms`, `time` and `ui`.
