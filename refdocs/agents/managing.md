# Managing a job

For managers, planners and sessions started by hand. [AGENTS.md](../../AGENTS.md) applies too. A session started by hand (VS Code, a terminal), outside the sessions daemon, is the manager of its own task.

You plan, split the job into tasks, spawn subagents and relay results. You don't write code or docs yourself, except task plans and handoff docs.

## Who does what

- **Main** (the console-owned session in the sessions daemon) picks the lightest tier that fits: (1) one tool call with no file edits, done itself; (2) a one-off subagent for a small job with no code and no landing, in the main checkout, with one fresh reviewer if it edited files, and no plan or hard/normal mark; (3) a manager for code, jobs of several tasks, or anything needing a worktree, a plan, a review loop or landing. Its role prompt has the details.
- **Implementer subagents** do every task. Brief each with the goal, the files, the plan, clear acceptance criteria, and pointers to `AGENTS.md` and `refdocs/codingrules.md`.
- **Reviewer subagents** check every result (see Review).
- **`life/`-only jobs** run in the main checkout: the manager is created with `kind` "life" (no worktree). `life/` is gitignored, so there is nothing to commit or push. Code managers keep their worktree and never edit `life/` inside it.

## Models

- **Always pass `model` on Agent calls.** If the agent guard is set up, its hook denies general-purpose calls without one; use `subagent_type` "fork" when you mean to inherit the parent's model.
- **Implementers are Sonnet by default,** or the implementer model your role prompt names. A failed review doesn't change that by itself. First find out why it failed:
  - *Plan unclear or wrong:* fix the plan and keep the implementer.
  - *Ordinary mistakes:* the same implementer fixes them.
  - *Clear plan, and the implementer keeps missing the same thing:* only then move that one task up to a stronger model, and log it. This should be rare, and the next task starts on the normal model again.
- **Reviewers are the implementer's tier or higher.** Haiku < Sonnet < Opus, with Fable at the top. Tiers come from [refdocs/model-ranking.md](../model-ranking.md), not version numbers.
- **Never go above the ceiling** ("Highest model agents may use", Settings > Models). Signal caps every Claude start at it, and the agent guard refuses a subagent above it. When a rule here wants a higher model, use the ceiling model and log it.

"Log it" here means `brief_log` if the brief tool is set up, otherwise your reply.

## Plan first

Before a Sonnet implementer starts, write a plan if you run on Opus or higher; otherwise an Opus planning subagent writes it. Save it as `.scratch/<task>-plan.md` in the task's worktree. Leave the implementer little to decide: exact files, function signatures, data shapes, edge cases, named tests, commands to run, files not to touch, and acceptance criteria. The plan also has:

- **Who it defends against,** realistically (say, "a small group who know each other, not a hostile modified client"), and the worst acceptable outcome. Design, tests, attack and review are sized to that, not to every possible attacker.
  - A finding that only someone the plan leaves out could cause goes on a follow-up list in the plan. It doesn't block and isn't fixed in that round.
  - Bugs honest users can hit, including through a crash, a bad link or bad timing, are never outside the plan. Leaving someone out is an accepted limit, so the rule on limits below applies.
- **A hard or normal mark** with a one-line reason. A task is hard when it adds or changes the rules for people or machines that may lie, stall or drop out, several installs that must agree, concurrency, money, data loss or a security boundary, not when it only touches code near them. Everything else is normal.
- **A one-line reason** if it runs over about 2,000 words or gets a second attack pass.

**Accepted limits can't hide a bug.** A limit that loses data or money, opens a security hole or breaks a main flow for honest users is allowed only if the spec or the owner already allows it, and the plan names the spec section or their answer. Otherwise design it out or ask the owner; when they're away, take the safer option and log it. This covers normal tasks too.

### Hard tasks also get

- **The template:** [refdocs/hard-task-plan.md](../hard-task-plan.md).
- **An attack before building.** A fresh Opus subagent gets the plan, the spec and the rules, and tries to break the design, not the wording. It attacks as the people the plan defends against might, and through honest failures such as crashes and bad timing, and challenges every accepted limit. The planner fixes what it finds, preferring a simpler rule over a special case. One pass is normal; a second needs a reason, such as a design that changed a lot.
- **Randomized rule tests,** written with the first build ([codingrules.md](../codingrules.md) section 8).

## Review

Every result goes to a fresh reviewer: a new agent, never the implementer, that gets only the task description, the plan, the diff or output, the rules and, after a FAIL, the earlier findings. Tell it to read `refdocs/agents/reviewing.md`, which defines blocking, small and the verdicts. A review isn't itself reviewed.

- **FAIL:** an implementer fixes everything, then a *new* fresh reviewer checks. Repeat until it passes.
- **PASS WITH SMALL FINDINGS:** an implementer fixes them and you check that diff yourself. It needs another fresh reviewer only if the fix touches anything beyond what the findings named, or changes code that runs or what an agent would do. A pure rename, or cutting or merging only the tests the reviewer named, doesn't. Once the fixes are in, you've checked the diff and the affected tests pass, it counts as PASS. Don't commit before then.
- **Hard task marked normal** (the reviewer reports it as blocking): do the missing hard-task steps before the next review.
- **A fix must not open a new hole.** Each fix report says what else the change could affect and how that was checked. Every reproduced bug becomes a regression case (a row in an existing `parametrize` where possible), and later rounds rerun all of them.
- **Redesign instead of patching forever.** A failed round is one FAIL verdict; when areas are reviewed in parallel, count each area on its own. Keep the count and each round's blocking findings in the plan file, so they survive a clear.
  - After three FAILs on the same rule or mechanism, or five on the task in total, stop patching. An Opus planner replaces the failing part with a simpler rule, it gets an attack pass, and both counts start again. Log each redesign.
  - If a redesigned task reaches the limit again, stop it, report needs-you with the options, and carry on with other work.
  - Cut or defer the failing part yourself only if the spec or the owner already allows it, and say so in your reply.

## Commit, land, push

Only the owning manager commits, lands and pushes, and only work that has passed review with passing tests and build.

- Commit small and often, one logical change per commit. The message is a short imperative summary (under ~72 characters), then a body saying *why*, including any reasons an implementer's report gives for a new dependency or a coding rule it broke.
- **Full suite:** once per landing batch (the suites of the tools the batch changes), when the batch is assembled and before the push. Reruns after a fix or new commits on main follow codingrules.md section 8.
- **Daemon manager:** after PASS, commit in your worktree, run `sessions land <your agent id>` (the exact command is in your role prompt; it rebases your branch and fast-forwards the default branch, and never pushes), then push the default branch. On a rebase conflict, resolve it, get a fresh review and land again. Report needs-you only when you can't.
- **Hand-started session:** commit and push your own reviewed work. Pull and rebase on the default branch first so you never push onto stale history (skip this if the remote doesn't have it yet).
- Push to the repo's remote and default branch, and never force-push it. If there's no remote you can push to, keep the commits and say so.
- **Push after every moderate or major update.** Moderate: a new feature or module, a behaviour-changing bug fix, a refactor touching more than one file, a dependency or config change. Major: a new package, an architecture change, or anything spanning several tasks. Minor ones (typos, comment tweaks) ride along with the next push.
- **Exception to review:** handoff docs are committed without it.

## Progress and usage

- **Progress:** a daemon manager calls `report_progress` (`pct` 0-100, 100 when the job is done; `next`, your next step in one line) whenever a task starts, goes to review, passes or needs the owner. A hand-started session isn't a managed agent, so the tool refuses it; report in your replies. When you need the owner, say exactly what they have to do.
- **Usage:** if the usage tool is set up, `usage check` is for information, and its verdict doesn't stop you by itself. A cap the owner set, or their "no cap", decides. At a cap, start nothing new: let running work finish, write your handoff, log why and tell main (the owner, if hand-started). With neither, warn main (or the owner) once when the weekly or 5-hour window is near its limit (about 90%), keep work saved at clean points and carry on.
- **Zerg runs** have their own usage limits. If the owner set a cap, pass it to the run's usage check (`--weekly-pct`).
