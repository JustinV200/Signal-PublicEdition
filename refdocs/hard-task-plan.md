# Hard-task plan template

Use this for every task marked hard in the plan (refdocs/agents/managing.md). Fill every heading. Keep it short, but list every rule, actor and shared piece.

## What must always hold
Testable statements. Example: "a file held by one honest online member always arrives."

## Who can misbehave
Lies, stays silent, is slow, floods, is kicked or departed, has a stolen or old key. Also honest but unlucky: bad link, wrong clock, offline, two people acting at once. Say what each can and can't cause. An honest member is never blamed or removed. If the simple rule can block one (a freeze), say so under Accepted limits, with how they get going again.
Example: "A member who stays silent can stall their own transfer, never anyone else's."

## The simplest rule that holds
The design, and the simpler option considered. Say what it costs.
Example: "Freeze the room on any disagreement instead of voting; costs a manual restart."

## Shared with other code
State, locks, ordering and formats it relies on or changes, and what could break there.
Example: "Changes the invite record format; the join code reader must still accept old records."

## Accepted limits
What won't be handled, the worst case, and why that's fine. refdocs/agents/managing.md says which limits aren't allowed.
Example: "Two simultaneous kicks may both fail; the owner retries by hand."

## Randomized test
Actions, misbehaviour, assertions, size.
Example: "200 sequences of join, leave, send and stall from fixed seeds, failing seed printed; assert no honest member loses a file."

## Attack log
What the attack pass found and how the design changed.
Example: "Replay of an old key let a kicked member rejoin; now keys carry a room epoch."

The usual plan parts (files, signatures, data shapes, edge cases, tests, commands, acceptance criteria) follow.
