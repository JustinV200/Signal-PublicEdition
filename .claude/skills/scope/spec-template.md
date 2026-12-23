# <Project> spec

**Scoped:** <YYYY-MM-DD>   **Status:** draft   **Location:** <repo/path where it will live>

Legend: **[E]** explicit: the user picked an option (Recommended included) or typed an answer. **[D]** default: they said "your call" or skipped, or it was decided without asking (e.g. repo conventions).

Where the notes go: Mission and goals -> 2. Out of scope and Not applicable -> 3. Facts and context -> 4. Constraints -> 5. Decisions -> the matching section plus the decisions log (19). Open questions -> 21.

## 1. Overview
What it is, the problem it solves, and who it's for, in a short paragraph.

## 2. Mission and goals
**Mission:** one paragraph on what the project is for and why it exists, opening with the one-sentence mission statement the user agreed to.

**Goals:** each with its success criterion (how it's measured, and the target). Each marked [E] or [D].

## 3. Out of scope
- **Not building:** what it explicitly won't do, each with a short why. Each marked [E] or [D].
- **Deferred:** what's left for later versions, each with the version or trigger that brings it in. Each marked [E] or [D].
- **N/A areas:** checklist areas that don't apply, each with why.

## 4. Context
Background and facts from the notes: existing code, prior tools, why now, anything learned from the user or the repo.

## 5. Constraints
Budget, deadlines, hardware, OS, licences, time the user can spend. Each marked [E] or [D].

## 6. Users and use cases
Who uses it and the main scenarios, most important first.

## 7. Features
One subsection per feature:

### 7.x <Feature name> [E|D]
- **Trigger / inputs:**
- **Behaviour and rules:**
- **Outputs:**
- **Edge cases and errors:** each with how it's handled and shown.
- **Acceptance criteria:** checkable bullets ("Given X, when Y, then Z").

## 8. UX and flows
Surfaces, screens, step-by-step flows, empty/loading/error states. ASCII mockups are fine; never rely on colour alone for meaning.

## 9. Data model and storage
Entities, fields and types, relations, where data lives, retention, migrations, backup.

## 10. Architecture
Components, their responsibilities and boundaries, how they talk, and a simple diagram. Repo/folder layout.

## 11. Tech stack
| Layer | Choice | E/D | Why | Alternatives rejected |
|---|---|---|---|---|

## 12. Integrations and APIs
Each external service: what it's used for, auth, limits, failure handling.

## 13. Security and privacy
Access rules, secrets, untrusted input, sensitive data, approvals.
**Trust and misbehaviour:** who could misbehave and how, what must never happen, what must always hold for honest users, and the accepted limits.

## 14. Non-functional requirements
Performance and scale targets, offline and failure behaviour, configuration (keys, defaults, where it lives).

## 15. Testing
What's critical to test, fakes used, test levels. What's deliberately not tested.

## 16. Deployment and operations
Install, run, update, logging, monitoring, rollback.

## 17. Milestones
Ordered list; each milestone with its deliverables and done criteria. Mark the MVP cut.

## 18. Assumptions
Things taken as true without being confirmed.

## 19. Decisions log
| # | Decision | Chosen | E/D | Alternatives | Why |
|---|---|---|---|---|---|

## 20. Risks
Each with likelihood, impact and mitigation.
**Hard parts:** the pieces most likely to go wrong, each with how it's simplified, or the spike that comes first.

## 21. Open questions
Each with the recommended answer.
