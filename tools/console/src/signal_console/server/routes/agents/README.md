# server/routes/agents

`commands.py`: `GET /api/agent/commands?agent=` (the agent's commands, then the catalog's skills) and `POST /api/agent/command` (run one; a readout is a 200 `{text}`, a framed request to main a 202 `{id}`). Both door: local. A refused command is a 400 `{error}`; an unreachable daemon is a 502 `{error}` without internal details. The logic is in `agents/commands`.

`remove.py`: `GET /api/agent/remove-check?agent=` (what a close would cancel, as camelCase fields built one by one from the daemon's reply, no paths) and `POST /api/agent/remove {agents, onlyInactive?}` (1 to 25 ids; always `keep_worktree`, so a worktree and branch stay; with `onlyInactive` each id is checked against a fresh tree and skipped when gone, main, pinned or active again; reply `{removed, skipped: [{agent, reason}]}`). Both local door.

`tree_marks.py`: `POST /api/agent/pin {agent, pinned}` (local door), `POST /api/agent/opened {agent}` and `POST /api/agent/read {agent?}` (both doors; `read` with no agent marks every agent's messages seen). Each asks the bridge to read the tree again.

`model.py`: the model menu. `GET /api/agent/models?agent=` (the daemon's `switch_options`), `POST /api/agent/model {agent, model}` (`switch_model`) and `POST /api/agent/subagent-model {agent, subagent, model, when}` (`subagent_model`). All local door; both POSTs ask the bridge to read the tree again. A refusal is a 502 `{error}` in the daemon's words.

`transcript.py`: `GET /api/agents/{agent}/subagents/{sub}/transcript?after=|before=` (local door only: transcripts hold file contents and local paths). Passes the daemon's page through. Its text is untrusted; pages show it as plain text.

`owner_start.py`: `POST /api/agent/owner-start {request, repo, prompt, name?, kind?}` and `POST /api/agent/owner-start/result {request}`, which start a manager without the room mark once the owner clicks Allow in a window on the PC. Both are door `remote` only so the phone gets a 403 in words: any page but the PC's is refused before the body is read or the daemon is touched. A good reply is `{request, state, reason, agent, error}`. 409 means the daemon refused the call: from `owner-start` that means nothing started, but from `/result` it says nothing about whether the manager started. 502 means the outcome isn't known. Each request makes one daemon call; sending again is the page's job.

`private_start.py`: `POST /api/agent/private-start {request, repo, prompt, model, name?, allow?}`, from the PC's own page only, starts a private job (tools/sessions).

`ids.py`: `checked_agent_id`, the shared 400 check for ids (a helper, no routes).
