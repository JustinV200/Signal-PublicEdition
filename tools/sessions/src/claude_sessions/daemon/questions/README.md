# daemon.questions

Questions an agent asks the owner mid-task (Claude's `AskUserQuestion`; spec 7.5a, plan D8). Only main and managers ask: subagents can't use the tool, so the adapter skips one that claims to come from a subagent.

- `QuestionRequest(session_id, asker_name, repo_name, questions)`: one ask; `questions` are `agents.Question`s (text, header, options, multi-select, recommended).
- `QuestionRouter(pending, dialog, presence)`: `ask(request)` returns the answers keyed by question text, or None when skipped. The approval gate calls it for every ask, and never checks full auto first, so full auto never answers a question.
  - Fresh viewer presence (shared with the approvals): the question waits for the console.
  - Otherwise the desktop dialog shows it while it also waits as an event, so main can relay an answer from a text or voice reply. The first answer wins and closes the other.
- `PendingQuestions(publish, timeout_s=900)`: `open(request, route)` publishes a `question` event `{id, route, asker, repo, questions: [{question, header, options: [{label, description}], multi_select, recommended}]}` for the asking agent and returns its id (`q-` and 8 hex digits). `wait(id)` returns the answers; when it ends a `question_resolved` event `{id, outcome}` follows (`answered`, `skipped`, `timed_out` or `cancelled`). The timeout (`Settings.question_timeout_s`, 15 minutes) skips. `answer(id, answers | None)` answers or skips (None). Each key names a question by its exact text (the console) or its 1-based number as a string (main, since its relay note shows the text escaped and shortened); the agent always gets the answers keyed by text. It returns False for an id that isn't waiting, and raises `QuestionError` for an empty map, a key that is neither a question's text nor its number, two keys for one question, or a blank answer.
- `PendingQuestions.agent_of(id)`: who asked a waiting question, so an unmarked main can't answer a marked agent's.
- `DialogAsker(show_choose=signal_confirm.choose_async)`: shows each question of an ask in its own `choose` dialog (options, the recommended one labelled, and Other), one dialog at a time across agents. Closing a dialog skips that question; skipping all of them skips the ask. A multi-select question takes one pick or a typed list there.

Depends on: `agents` (the question types), `approvals` (`ViewerPresence`), `config` and `signal_confirm` (`packages/confirm`).
