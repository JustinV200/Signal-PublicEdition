# signal_rooms.agent

Any member asks the room agent something. The ask is a signed `agent` item everyone sees, and it
names the **runner**: the member whose machine runs it. That machine starts a run through
`sessions room-run` and posts the answer as signed replies. By default everyone runs, and pays
for, their own asks.

## Flow

1. `RoomAgent.ask`: if the payer setting lets this PC run it, the runner is us. Otherwise
   `agent_offer` (an rpc) asks allowed members until one says yes.
2. The runner's worker tick takes a fresh ask naming it, saves a row with a run id
   (`<state>/rooms/<id>/agent.json`), then says `start`.
3. Each tick polls the run; a finished answer is posted as `reply` items.

One fresh agent per ask. Each run gets the shared thread inside `signal_untrusted.framed`, with
this PC's notes about the room framed in it too.
A run may end by asking other members' PCs for help: see `requests/`.
Compact and Clear are rules about what a run is shown, not commands to an agent.

The asker can stop their own run (`stop_asks`, a signed `stop` item). The runner's agent can ask
the asker a question: a `question` item, shown on the asker's PC only (`AskerQuestions`, every 6 s),
answered by an `answer` item. The answer fills the question and approves nothing; the whole room
sees both. Two lanes per
room, our own asks and everyone else's, one run at a time in each.

## What always holds

1. An ask is run only by the member it names, and at most one run is ever started for it, across
   crashes, restarts, timeouts, re-ordered logs and clock changes.
2. This machine never runs another member's ask unless its owner consented, the payer setting
   allows it, and both are members at `read_only_agent` or higher.
3. At most 12 runs an hour for any one other member and 30 an hour per room, by this PC's clock.
4. A run never has more than the lower of the asker's and the runner's mode, and only this
   owner's picks. Room full auto applies only to this member's own asks.
5. Member text reaches the agent only inside the data frame or `skills.skill_block`.
6. No run is given another run's tool results (except the answers to its own requests), or agent
   thread text from before the last Clear.
7. Nothing local (paths, stderr, settings) is ever posted to the room.
8. No run for an ask is alive without an unfinished row for it. A run that should end (kick,
   Clear, mode drop, consent off) is stopped within 30 s while the room is open and the sessions
   daemon answers. While the room can't be judged, nothing changes and no answer is dropped. A
   read-only run has no row; its time limit bounds it.
9. A taken ask gets its answer once, whole and in order, or fixed words. A finished answer is
   never thrown away, except after a kick, a Clear or the room's end.
10. A taken ask is answered within 3.5 hours, while this PC is on and its sessions daemon
    answers.
11. Nothing here sends room text to main, a manager, the voice hub or the brief. The only
    sessions commands called are the `room-run` ones.

Before answering an ask with words sessions didn't give as the run's own end (`paused`, a
waiting row, a skill refusal), the run id is stopped: a `start` whose caller timed out can still
arrive, and `full` or `paused` leave the id free for it.

## Consent

`contribute` (this owner's choice) if set; otherwise yes only if we signed the room's payer
setting in this membership. Picks, full auto and contribute count only under the membership and
mode they were given under (`choices/`). Turning something off always works.

## Public API

`RoomAgent` (the `room_agent` component: `ask`, `compact`, `clear`, `status`, `access`,
`set_access`, `tools`, `runner_for`, `run_read_only`, `runner`, `publish`, `offers`),
`stop_asks`, `info` (`context` or `cost` words for this PC), `AskerQuestions`,
`AccessChange`, `AccessRefused`, `AgentRefused`, `AgentUnavailable`, `OFFER_METHOD`.

`status` answers `{"enabled", "mode", "payer", "runners", "contributing", "thread_pct",
"last_compact", "last_clear", "last_error", "asks": [{"ask", "asker", "runner", "since",
"state", "run"}]}`. `state` is `waiting`, `working`, `asking` or `unanswered`. The text of the
run `asks[].run` is on the sessions event stream under that id.

`agent/rules/` holds the pure rules (who may run, lanes, budget, a run's permissions),
`agent/requests/` the help between members' PCs, `agent/questions/` the questions to the asker
and `agent/owner/` this owner's choices and commands.

Depends on `sessions_cli`, `chat`, `choices`, `store`, `skills`, `sync`, `log.rules`,
`membership` (and the `report` component), `code.bundle.transfer.link`, `checks`, `owner_only`, `signal_untrusted`. The
daemon wires it in `daemon/workers/agent.py` and `daemon/api/routes/agent/`.
