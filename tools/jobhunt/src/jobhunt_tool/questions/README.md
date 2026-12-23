# questions

Form questions a run couldn't answer from `profile.md`, answered by the owner on the console.

- **The run registers them** (`add_questions`, from `jobhunt questions add --from=FILE`) when it logs a row `needs-info`. Identical questions across applications share one id (`q-` + 10 hex of the normalised text), so they make one card.
- **Answers go into `profile.md`** under `## Application answers` (`profile.py`), never overwriting a different line without `replace` (`AnswerConflict`). `questions.jsonl` holds only `add` and `skip` events.
- **Own questions** (`answer --question TEXT`, the job-profile skill): the owner's own question, saved by the same writer; one a run registered is answered as that question.
- **A needs-info row retries** once every question registered for it is answered (declining counts) and it isn't skipped (`view.py`).
- **Home gets one brief wait per open question** (`brief_sync.py`, key `jobhunt:<id>`, untrusted, with `decline`). `sync_brief` pulls answers given on Home into profile.md, logs waits and closes the rest. Idempotent; `run.ps1` runs it before and after each run.
- **A Home answer counts only for jobhunt's own wait** (`is_own_wait`: untrusted, source `jobhunt`, the title and ask this question gives; the detail isn't compared). Both the sync pull and `answer --from-home` check it, so a wait forged under a `jobhunt:q-...` key never reaches profile.md.

Public API (`__init__.py`): `add_questions`, `answer_question`, `answer_own_question`, `skip_application`, `sync_brief`, `build_view`, `view_json`, `load_state`, `default_files`, and the types `Question`, `Asked`, `QuestionFiles`, `QuestionsError`, `AnswerConflict`. Every function takes its files as a `QuestionFiles`; `default_files()` builds it from `paths` at call time, for the CLI and the Linux run.

Writes only `questions.jsonl`, profile.md and the brief; never `applications.csv` (the run owns it).

Trust: question text, options, company and title come from job sites. They are cleaned (NFKC, control characters, length caps), shown as text only, and written to profile.md as a quoted `Form question "..."` with `"` turned into `'` and comment marks removed. The section intro says the quoted part is page data and only the answer is the owner's.

Known effect: Done on Home (bulk) closes a jobhunt wait without an answer; the next sync re-logs it while the question is still open. To clear it, answer, decline or skip.

Depends on: `signal_brief` (the waits), `signal_jsonstate` (the lock), `paths` (`default_files` only), the standard library.
