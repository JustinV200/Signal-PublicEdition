# agentguard

Claude Code PreToolUse hook (matcher `Agent`) with two rules:

1. Denies a `general-purpose` / `claude` / untyped Agent call with no `model`, because it would inherit the parent's Opus/Fable model. Forks, custom agent types and any call that passes a `model` pass this rule.
2. Denies a model above the **model ceiling** ("Highest model agents may use", Settings > Models). Forks are exempt (they inherit a parent whose own start was capped). For a custom type with no `model` in the call, the `model:` in its project definition (`.claude/agents/<type>.md`, found through `CLAUDE_PROJECT_DIR`) is checked; user and plugin agents aren't looked up.

- Entry point: `python -I -m agentguard.hook` (stdin: hook JSON; stdout: deny JSON or nothing).
- Extension point: `agentguard.hook.model_problem(tool_input, ceiling=None, agents_dir=None) -> str | None`.
- Fails open: any error exits 0 with no output.
- Depends on: nothing (stdlib only).

## The ceiling

The console writes `tools/console/.state/model-ceiling.json` in the **main checkout**:
`{"version": 1, "highest": "haiku" | "sonnet" | "opus" | "fable" | null}`. No file, or `null`, means no limit. A file that exists but can't be read, isn't JSON or holds an unknown value fails closed at `sonnet`. The hook finds the main checkout from its own location, so an agent in a linked worktree reads the same file.

`src/agentguard/model_ceiling.py` is the canonical module (tiers, `clamp_model`, `cap_model`, the reader). Every tool that starts Claude holds a byte-identical copy (tools stay standalone); `tests/test_model_ceiling.py` fails if one drifts:

| Tool | Copy |
|---|---|
| console | `tools/console/src/signal_console/models/model_ceiling.py` |
| jobhunt | `tools/jobhunt/src/jobhunt_tool/settings/model_ceiling.py` |
| mail-digest | `tools/mail-digest/src/mail_digest/models/model_ceiling.py` |
| analysis-chamber | `tools/analysis-chamber/src/analysis_chamber/agents/options/model_ceiling.py` |
| trading-desk | `tools/trading-desk/src/trading_desk/agents/runtime/model_ceiling.py` |
| audiohub | `tools/audiohub/src/audiohub/kernel/dispatch/model_ceiling.py` |
| whiteboard | `tools/whiteboard/src/whiteboard/agent/models/model_ceiling.py` |
| scheduler | `tools/scheduler/src/signal_scheduler/guards/model_ceiling.py` |
| sessions | `tools/sessions/src/claude_sessions/models/model_ceiling.py` |
| zerg skill | `.claude/skills/zerg/scripts/model_ceiling.py` |

Not clamped: brief triage (pinned to Haiku, tier 1 can't exceed any ceiling) and the usage poll (`claude -p /usage` names no model and makes no model turn).
