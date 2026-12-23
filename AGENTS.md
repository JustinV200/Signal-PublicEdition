# AGENTS.md

Rules for every AI agent in this repo, subagents included. They're short on purpose: read these, then the file for your role in the table at the end. "The owner" is whoever runs this copy of Signal.

## First run and setup

If `.setup/progress.json` doesn't exist (the repo isn't set up yet), or the user says "setup", "set up", "get started" or "setup <tool>", use the `setup` skill ([.claude/skills/setup/SKILL.md](.claude/skills/setup/SKILL.md)); it opens the setup window (the wizard in the Signal console) unless the user wants it in chat. If they say "tour", "how does this work" or "explain <tool>", use its guided tour. To change a tool's settings ("change the digest time", "use a different voice"), use the skill's `setup config` commands. Setup and the tour are run by the top-level agent directly; the delegation rules for managers apply to code changes, not to setup.

## Your task

- Do the whole task you were given and nothing outside it. Put anything else you notice in your report.
- If the plan or brief is wrong or unclear, stop and report. Don't invent a design.
- **Subagents** do their task themselves: no spawning agents, no committing, landing or pushing. Leave the work in the working tree and end with a report: the files you changed, the tests you ran and their result, what you skipped or didn't check, and any risk.
- Writing or reviewing code: read and follow [refdocs/codingrules.md](refdocs/codingrules.md) first. Run only the tests your change can affect (its section 8).

## Always

- Commit attribution (for example `Co-Authored-By` lines) follows the owner's Claude Code `attribution` setting.
- **Never commit** secrets, `.env` files, build output, large binaries or anything under `life/`.
- **Outbound writing** (emails, messages, posts, documents written for other people) goes through the `copytone` skill ([.claude/skills/copytone/SKILL.md](.claude/skills/copytone/SKILL.md)) once writing samples have been added to it (`setup copytone`). Internal repo files are exempt.
- **Never let colour alone carry meaning**; add a word, number or symbol.

## life/

`life/` is an optional, gitignored knowledge base for the owner (responsibilities, weekly plans, an inbox). If it exists, read [life/README.md](life/README.md) for context and keep it updated when you learn something relevant. It's edited in the main checkout, never in a worktree, where it's missing or stale.

## Read this if

| You are | Read |
|---|---|
| a manager, a planner, or a session started by hand (VS Code, a terminal) | [refdocs/agents/managing.md](refdocs/agents/managing.md) |
| a reviewer | [refdocs/agents/reviewing.md](refdocs/agents/reviewing.md) |
| building or reviewing any screen | [refdocs/agents/ui.md](refdocs/agents/ui.md) |
| at **<!-- setting:context-handoff-percent -->75<!-- /setting -->% of your context window** (estimate early if you can't see a number; `setup config agents` changes it) | Stop starting new work and hand off: [refdocs/agents/handoff.md](refdocs/agents/handoff.md) |
