# api/scheduler

Typed calls for the scheduler routes the Scheduler page and Home's tree use: `GET /api/scheduler/history`, `/waits`, `/mail-accounts` and `/repos`, `POST /api/scheduler/preview`, `/save`, `/test-run`, `/pause`, `/resume`, `/delete`, `/run`, `/wait/cancel`, `/wait/edit`, `/tool-action`, `/tool-set`, `/setup-task`, `/setup-task/set` and `/commands`. Every one is local-door only.

Public API (`index.ts`): `getHistory`, `getMailAccounts`, `getRepos`, `previewTrigger`, `saveSchedule`, `testRunSchedule`, `writeSchedule`, `getWaits`, `cancelWait`, `runToolAction`, `setToolSchedule`, `setupTaskAction`, `setSetupWhen`, `editWait`, `getCommands`, `setCommands`, the parsers `parseChecked`, `parseLink`, `parseResult` and `parseRunEvent`, and the types.

A preview also answers `checked` (poll every N minutes, or subscribe) and a history run its fired `event`. A write answers `200` with the scheduler's own JSON, so a refusal comes back as `{ok: false, errors | error}` (`WriteReply`) rather than a throw; the page words it. `cancelWait`, `editWait`, `runToolAction`, `setToolSchedule`, `setupTaskAction` (`SetupTaskReply`: `ok` and setup's `messages`) and `setSetupWhen` resolve on success or throw with the server's words (a 502). Nothing here carries the scheduler's write token: the console server reads it per write and keeps it.

Imported by its own path, not through `api/index.ts`. `setCommands` waits for the owner's answer on the desktop dialog (up to about 2 minutes) and answers `CommandsReply` (`timedOut` marks a refusal that took the whole wait); `getCommands` returns the Advanced data unparsed, for the page to parse.

Depends on `api/client` and `api/parseFields`.
