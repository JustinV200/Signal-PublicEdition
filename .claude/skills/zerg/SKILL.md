---
name: zerg
description: >
  Run one task as a swarm. A planner splits it into the smallest independent
  units, each owning its own files, and orders them into waves by their
  dependencies; every unit in a wave then runs at once as its own subagent,
  with retries, one integration unit that merges and runs the full checks, and
  parallel fresh reviewers. Shows a preflight first (units, waves, models,
  estimated cost, current usage). Use on "/zerg", "zerg this", "zerg <task>"
  or "fan this out as wide as it goes".
summary: Splits one task into many small parts, runs them all at once with agents, then merges and reviews the work.
argument-hint: "<task> [--auto]"
---

# Zerg

Run one task as wide as it splits. You are the run's manager: a planner plans, units build, reviewers review. You launch, merge, report and land, and you don't write the code yourself.

**Rules that never bend**
- Run as a manager (a session that can spawn subagents, commit and land), never as a subagent. If you're the main session of a sessions daemon, hand the request to a manager instead.
- Units never share a file. Each unit may create, edit or delete only the paths in its `owns`, and no two units own the same path. Shared files (an index, a registry, a lockfile, a dependency manifest, a changelog) belong to the integration unit alone.
- There's no cap on agents: every unit in a wave launches at once. A rate limit only delays a launch (step 4) and never fails a unit.
- Pass `model` on every Agent call, and never go above the model ceiling. `preflight` already caps each unit's model.
- Your repo's own rules (AGENTS.md or similar, and the files it points at) still apply: a plan, fresh review, and only you commit and land. Units and reviewers never commit, push or spawn agents.

`zerg.py` below means `uv run --no-project --python 3.12 python .claude/skills/zerg/scripts/zerg.py`, run from your worktree's root. It needs git and nothing else, and every command prints one JSON object.

## 1. Plan

Pick a slug (1-40 characters from a-z, 0-9 and -) and make the run folder `.scratch/zerg-<slug>/` in your worktree. Spawn one planner subagent (model opus, or the ceiling if that's lower) and give it the task, the files the user pointed at, your repo's rules and planning standard, and [unit-graph.md](unit-graph.md). It writes:
- `graph.json`: the units and their dependencies, exactly as unit-graph.md defines them;
- `plan.md`: one section `## <unit id>: <title>` per unit, detailed enough that the unit has little to decide (exact files, signatures, data shapes, edge cases, tests and commands).

It splits as finely as the work allows while keeping every unit's files disjoint, and runs `zerg.py check <run>/graph.json` until that prints `"ok": true`. Run `check` yourself afterwards too. If it fails, send the problems to a new planner. If your repo's rules mark some units as hard, their plan sections follow those rules, and the plan attack happens here, before preflight. The attack is one fresh subagent per hard area, all in one message. Run the usage check from section 2 first. If its verdict is `pause`, stop here and report; when the run resumes, do the attack before preflight. Attack findings go to a new planner, then run `check` again.

## 2. Preflight

1. **Usage:** find the main checkout with `git rev-parse --path-format=absolute --git-common-dir`, which prints `<checkout>/.git`. If `<checkout>/tools/usage` exists, run `uv run --project "<checkout>/tools/usage" --frozen --no-sync usage check --json --refresh` and save its output to `<run>/usage.json`. Pass the stop limits your instructions name (`--weekly-pct N`, `--five-hour-pct N`); if they name none, use the defaults. If there's no usage tool, or the check fails, go on without the file.
2. **Preflight:** run `zerg.py preflight <run>/graph.json --usage <run>/usage.json`. Leave out `--usage` if you have no reading. Add `--auto` when the arguments include `--auto` or the user said full auto or not to ask.
3. **Show it:** put its `summary` lines and `warnings` in chat, then the units as a table with id, title, wave, model, size and the number of files owned.
4. **Act on `decision`:**
   - `refuse`: say why (`reasons`), change nothing, and stop.
   - `confirm`: ask once with AskUserQuestion, offering "Start (Recommended)", "Change the plan" and "Cancel". On Change, give the user's words to a new planner and go back to `check`.
   - `go`: start.

## 3. Waves

`preflight`'s `waves` lists the unit ids of each wave. The last wave is the integration unit on its own. Before every wave after the first, run the usage check and `preflight --auto` again. On `refuse`, launch nothing more, let the running units finish, then report what's done and why you stopped. Act only on `refuse` here; the user already confirmed.

For each wave:
1. **Worktrees** for its `code` units: `zerg.py worktrees <run>/graph.json --base <your worktree> --root <your worktree>/.claude/worktrees/zerg-<slug> <ids...>`. This snapshots your worktree as it is now, earlier waves' merged work included, without committing anything, and gives each unit its own worktree. Keep the `snapshot` and each unit's path. `in_place` units edit their owned files where they are and get no worktree.
2. **Launch** every unit of the wave in ONE message: one Agent call each, `description` "<id>: <short title>", `model` set to the unit's model from preflight, in the background, using the brief below. If you have a Workflow tool and the user has opted in to workflows, you may run the wave as one workflow instead.
3. **As each unit reports,** merge it (step 6) and update progress (step 8). Start the next wave once every unit of this one is merged or has finally failed.

Unit brief:

```
You are unit <id> of a zerg run: <title>.
First read <your repo's rules files, e.g. AGENTS.md and the coding rules it names>, then the section "## <id>" of <absolute path of plan.md>.
Work only in <absolute worktree path> (in place: <absolute checkout path>). Use absolute paths: your shell's directory resets between commands.
You may create, edit or delete only these paths (a path ending in / is a whole folder): <owns>. Read anything else. If the job needs a change anywhere else, don't make it: say so in "error".
Inputs: <reads, plus the results of the units it depends on>.
Acceptance: <acceptance>.
Verify: <verify commands>. Run only these targeted checks, no full suites or builds.
Don't commit, push or spawn agents.
Reply with only this JSON:
{"unit": "<id>", "status": "done" or "failed", "files_changed": ["path"], "verify": "the last 20 lines of verify output", "notes": "what you found or decided, 3 lines at most", "error": null or "why it failed"}
```

## 4. Rate limits

If an Agent call is refused or errors because of a rate limit or overload (429, "rate limit", "overloaded", "too many requests"), the unit hasn't failed. Put it on a waiting list. Each time a running unit finishes, launch every waiting unit again in one message. If nothing is running, wait about a minute and try again. Say it in words in your progress, e.g. "38 running, 12 waiting on rate limit".

Heavy local work is the only thing you may hold back. If units' verify runs overload the machine, tell later units to run their verify one at a time. That protects the machine and doesn't cap agents.

## 5. Retry and escalate

A unit has failed when it reports `failed`, when its reply isn't the JSON, or when its merge is refused (step 6). Then:
1. Retry it once on the same model, with the error, in a fresh worktree (`zerg.py worktrees` again for that id).
2. If it fails again, retry it on its `escalate_to` model from preflight (Haiku goes up to Sonnet, Sonnet to Opus), with both errors, and log the escalation where your rules say (e.g. `brief_log`). If `escalate_to` is null, the ceiling allows nothing higher and the unit has failed.
3. A failed unit's dependents don't run. Finish everything else, then report the failed units and their errors.

## 6. Merge

For a `code` unit that reports done, run `zerg.py collect <run>/graph.json --unit <id> --worktree <its path> --snapshot <sha> --into <your worktree>`. It copies the unit's changes into your worktree. If it returns `"ok": false`, it copied nothing and `outside` lists the files the unit touched but doesn't own. That's a failure (step 5), with those paths as the error. An `in_place` unit's edits are already in place: check its `files_changed` against its `owns`.

The integration unit runs last, in your own worktree (no `worktrees` call). It edits only the shared files it owns, then runs the full checks in its `verify` (whole test suites, lint, builds). If a check fails because of another unit's file, that unit gets a retry (step 5) and integration runs again.

When the run ends, however it ends, run `zerg.py cleanup --base <your worktree> --root <your worktree>/.claude/worktrees/zerg-<slug>`.

## 7. Review

Split the merged diff by area (a package, a tool, the docs) and spawn one fresh reviewer per area, all in ONE message. Each one gets the task, its units' sections of plan.md, the diff of its area and your repo's review rules (tell it to read the repo's reviewer rules, e.g. refdocs/agents/reviewing.md, if it has them), and returns the verdict your repo's rules define or, without any, PASS or findings marked blocking or small, with file and line. A reviewer's model must be at least the highest model that worked on its area and never above the ceiling: Opus unless your rules say otherwise. Blocking findings go to a fix subagent for that area (with the same owns), then to a new fresh reviewer, until every area passes. For small findings, and for redesigning after repeated failures, follow your repo's rules (count failed rounds per area, not across the run); without any, fix small findings and check the diff yourself. Then commit and land as your rules say.

## 8. Report

- **While it runs,** after each merge: progress `pct` = units merged / total units x 80 (review and landing make up the rest), and a `next` line such as "wave 2 of 4: 31/50 units done; 38 running, 12 waiting on rate limit". Use `report_progress` if you have it, otherwise a short chat line. Units also show as subagents under you on an agent tree, if your setup has one.
- **At the end,** in a few lines: units done, failed and blocked; waves; models used and any escalations; retries; review rounds; what landed (commits); and each failed unit with its error. Use numbers and words, never colour alone.
