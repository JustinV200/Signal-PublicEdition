---
name: scope
description: >
  Exhaustive scoping interview for a new project or design. Asks the user question
  after question (each with a recommendation) about the goal, design, how it
  should work, tech stack and every detail, until they say "wrapup", then writes
  a detailed spec markdown. Use on "/scope", "scope this", "scope out a project",
  "interview me about a project", or when starting a new project or design session.
summary: Interviews you question by question about a new project, then writes up a detailed spec.
argument-hint: "[project name or one-liner]"
---

# Scope

Interview the user about a project until every detail is pinned down, then write a spec.
Asking many questions is fine. Missing a detail is the failure mode. Asking filler is not the fix.

**Runs top-level, writes its own files.** The interview needs AskUserQuestion, so it runs in the top-level session. Writing `scope-notes.md` and `spec.md` is an exception to any rule that sends every file through a reviewer: the interviewing session writes them directly, and they need no reviewer pass before commit, since they record the user's answers rather than code.

## 1. Start

1. **Resume check first.** If there are no arguments, or you're picking up after compaction or a handoff, look for an existing `scope-notes.md`: follow the handoff doc's pointer if there is one, else search this repo's `specs/*/` folders under `refdocs/` and `docs/`, and the target repo's `docs/specs/*/` and `docs/*/` if the project lives elsewhere. Skip a folder only if its notes say `Status: done`, or it has `spec.md` and the notes don't say `Status: wrapping up`. If several are left, ask which one.
   - With a handoff pointer, or after compaction mid-session, resume it directly.
   - Otherwise (no arguments, fresh start), ask "Resume <project> or start a new one?" with AskUserQuestion before resuming. If they pick new, go to step 2.
   - To resume: read the notes, take their slug and location, and carry on from their open questions. Don't re-ask anything they settle. If they say `Status: wrapping up`, go straight to section 6, which rewrites `spec.md` from the notes; otherwise skip to step 5.
2. Take the project name or one-liner from the arguments. If there isn't one and nothing to resume, ask for it.
3. Pick a kebab-case `<slug>` and where the files go. Always use a `<slug>/` folder, never plain `docs/`:
   - Project lives in this repo, or has no repo yet: `specs/<slug>/` under `refdocs/` if the repo has it, else under `docs/`. Create the folder if it's missing.
   - Project lives in another repo: that repo's `docs/specs/<slug>/`, or `docs/<slug>/` if it already keeps docs flat under `docs/`.
   - If `<slug>/scope-notes.md` already exists, never overwrite it silently: resume it as in step 1 unless it's done, else ask before starting fresh.
4. If the project already exists, skim its README, layout, configs and key files first. Don't ask what the code already answers; confirm it in one line instead ("Repo uses FastAPI + SQLite, keeping that.") and record it as a default.
5. Create `scope-notes.md` (format in section 5) before the first round, unless resuming.

## 2. The loop

Repeat until a stop condition in section 4 is met:

1. Pick the next unresolved details from the coverage checklist (section 3). Breadth first: one pass touching every area, then go deep on each, one area at a time.
2. **Only ask what would change the spec.** If a probe doesn't apply, or has only one sensible answer, don't ask: record it in the notes as a default (with the reason) or as N/A. Stay exhaustive on everything else.
3. Ask with the **AskUserQuestion** tool:
   - 1-4 questions per call, 2-4 options each (the tool adds "Other" for free text).
   - Recommended option first, with " (Recommended)" at the end of its label.
   - Each option's description says what it means and its main trade-off. The recommended one adds a one-line reason.
   - Short header chip (max ~12 chars, e.g. "Storage", "Auth", "Deploy").
   - Use `preview` when comparing concrete things: code snippets, file layouts, configs, ASCII mockups, schemas.
   - Use `multiSelect` when choices aren't mutually exclusive (e.g. which platforms, which integrations).
4. Questions that aren't multiple-choice shaped (names, exact wording, numbers, "describe the flow") go in plain chat. Still give a recommendation or example answer with a reason.
5. After every answer, update `scope-notes.md`, then ask the follow-ups that answer opened. Every answer should raise deeper questions: what happens on error, at the edges, at zero, at scale, when offline, on first run, on the second user.
6. Don't ask whether to keep going between rounds. Just ask the next questions.
7. Never re-ask something settled. If a later answer contradicts an earlier decision, point at the conflict and ask which wins.

Colourblind rule: Assume the user may be colourblind. In previews, mockups and diagrams never use colour alone for meaning; pair it with a label, symbol, number or pattern.

## 3. Coverage checklist

Cover every area exhaustively. Skip one only when it genuinely doesn't apply, and record why in the notes.

- **Mission and goals:** a one-sentence mission statement the user agrees to (what it's for, why it exists), the problem, for whom, why now, and measurable success criteria for each goal.
- **Users and use cases:** who uses it, top scenarios, frequency, skill level, single or multi-user.
- **Out of scope:** what's explicitly excluded and why, what's deferred to later versions (and what would bring it in), the v1 cut.
- **Features:** list them all, then drill into each one: trigger, inputs, outputs, rules, edge cases, errors and how they surface, limits, defaults.
- **UX/UI and flows:** surfaces (CLI, web, desktop, voice, board), screens, step-by-step flows, empty/loading/error states, accessibility (colourblind-safe).
- **Data model and storage:** entities, fields, relations, IDs, where it lives, retention, migrations, backups, import/export.
- **Architecture and components:** processes, modules/packages, boundaries, how they talk, sync vs async, state.
- **Tech stack:** language, frameworks, libraries, package manager, hosting/runtime, with alternatives considered.
- **Integrations and APIs:** external services, MCP servers, other tools in this repo, rate limits, API keys, failure handling.
- **Auth, security and privacy:** who can do what, secrets handling, untrusted input, sensitive data, permissions and approvals.
- **Trust and misbehaviour:** who or what could lie, stall, flood, leave or act at the same moment as someone else (people, other machines, outside services, agents); what must never happen; what must always work for honest users; and what the user would accept instead, such as freezing or refusing over a cleverer rule. Offer the simple, strict option as one of the choices. Skip only for a single-user tool with no outside input.
- **Performance and scale:** expected load, latency targets, data size, cost per run.
- **Offline and failure modes:** network loss, crashes, partial writes, retries, idempotency, recovery.
- **Configuration:** what's configurable, where config lives, defaults, env vars.
- **Testing:** what's critical to test, fakes for hardware/network, test levels (follow the repo's testing rules, if it has them).
- **Deployment, ops and monitoring:** how it's installed, started, updated, logged, alerted on, rolled back.
- **Repo layout and conventions:** folders, packages, entry points. If the repo has coding rules or conventions (`refdocs/codingrules.md`, AGENTS.md, standalone tools in `tools/`), recommend from them and don't re-ask them.
- **Milestones and priorities:** order of work, MVP cut, what each milestone delivers.
- **Constraints:** budget, deadlines, hardware, OS, licences, time the user can spend.
- **Risks and unknowns:** what could sink it, what needs a spike, what's still a guess.
- **Hard parts:** the two to five pieces most likely to go wrong. For each: can it be simplified, cut or deferred, or does it need a spike before it's planned?

## 4. Stopping

- **The user stops it:** only when "wrapup", "wrap up", "that's enough" or "done scoping" is the whole message or its plain intent. A bare "done", "ok" or "sure" inside an answer is not a stop. If it's ambiguous, ask "Wrap up now?" once instead of stopping. On a stop, go straight to section 6.
- **You run out:** only when every checklist area is resolved or recorded as not applicable, and no answer has an unexplored follow-up. Then say so, list any areas you marked N/A, and ask once: "Anything else before I write the spec?" If they add something, resume the loop.
- Never stop because you "have enough". Keep digging until one of the two above happens.
- Context: follow the repo's context-handoff rule (AGENTS.md), or hand off at about 75% of your context. `scope-notes.md` is current after every round, so the handoff doc just points at it. Its Next steps must say: "Invoke the `scope` skill and resume from <notes path>." The successor then resumes directly (section 1, step 1).

## 5. Notes file

`scope-notes.md` is the session's memory. Update it after every round, not at the end. Format:

```markdown
# Scope notes: <project>
Status: in progress | wrapping up | done   Location rule used: <this repo | other repo path>

## Mission and goals
- Mission: <one sentence the user agreed to>
- Goal: <goal> - success: <measure and target> (explicit | default)

## Out of scope
- [excluded | deferred] <item> (explicit | default) - why: <reason> - brings it in (deferred only): <version or trigger>

## Decisions
- [<area>] <decision> - <chosen> (explicit | default) - why: <reason> - rejected: <options>

## Facts and context
- <things learned from the user or the repo>

## Constraints
- <budget, deadlines, hardware, OS, licences, the user's time>

## Open questions
- [<area>] <question still to ask>

## Not applicable
- [<area>] <why>
```

**Explicit vs default:**
- **explicit:** the user picked an option (including the Recommended one) or typed an answer.
- **default:** they said "your call" / "whatever you think" or skipped the question, or you decided it without asking (repo conventions, single-sensible-answer probes, things the code already answers).

## 6. Wrapup

1. Set the notes to `Status: wrapping up`, then write `spec.md` next to them from the notes (overwriting any partial `spec.md` left by an interrupted wrapup), following [spec-template.md](spec-template.md). Include everything from the session; every notes section has a home in the template, and nothing gets dropped.
2. Every decision shows whether it was explicit or default. Anything never answered goes under open questions, along with the recommendation you'd go with.
3. Give the user the spec path, a 3-5 line summary, and any open questions left.
4. Set the notes to `Status: done`. Offer to delete `scope-notes.md`. Delete it only if they say yes.

Spec and notes are internal repo files, not outbound writing. The skill never commits them unless the user asks, except on a context handoff, where `scope-notes.md` is committed with the handoff doc. When committed, they skip review (see the top of this file).
