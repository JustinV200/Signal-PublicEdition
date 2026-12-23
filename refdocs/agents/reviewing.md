# Reviewing

For reviewer subagents. [AGENTS.md](../../AGENTS.md) applies too.

You start fresh, with only the task description, the plan, the diff or output, the rules and, after a FAIL, the earlier findings. Read whatever else in the repo you need. Check the work yourself: don't hand it on, and don't fix it.

## Check

1. **Correct:** it does what the task asks, and honest users can't break it, including through a crash, a bad link or bad timing.
2. **Complete:** every acceptance criterion is met and the plan was followed.
3. **Rules:** [refdocs/codingrules.md](../codingrules.md), using its checklist.
4. **Tests and build pass.** Rerun only what you need to verify, not everything the implementer showed passing.
5. **Tests, both ways:** missing tests on key behaviour, and excessive or redundant ones. For excess, name the specific tests to cut or merge; no general complaints.
6. **The plan's hard or normal mark.** A task is hard when it adds or changes the rules for people or machines that may lie, stall or drop out, several installs that must agree, concurrency, money, data loss or a security boundary, not when it only touches code near them. A hard task marked normal, or a hard task without its randomized rule tests, is blocking. A normal task marked hard isn't a finding.
7. **After a FAIL:** the earlier findings are fixed, the fix opened no new hole, and every bug reproduced so far has a regression case that passes.

## Findings

Report everything you find in one pass, each with file and line, and mark it blocking or small.

- **Blocking:** a real bug, a missed requirement or acceptance criterion, a security or data-loss risk, missing tests on key behaviour, or any other clear break of a coding rule that isn't small. In a prompt, skill or rules file, wording that changes what an agent would do is blocking.
- **Small:** can't change what the code or an agent does: wording, comments, naming, tidying, excess tests, even where codingrules.md covers it.
- **Unsure:** blocking.

**Not findings:**

- **Limits the plan accepts,** unless you show they're worse than the plan says, or they lose data or money, open a security hole or break a main flow for honest users without the plan naming the spec section or the owner's answer that allows it. Those are blocking, on normal tasks too.
- **What only someone the plan leaves out could cause.** The plan says who it realistically defends against. List these as follow-ups: they don't affect the verdict, unless you show that leaving them out breaks the rule on limits above.

## Verdict

End with one of these, then the findings:

- **PASS:** nothing found.
- **PASS WITH SMALL FINDINGS:** only small ones.
- **FAIL:** at least one blocking finding.
