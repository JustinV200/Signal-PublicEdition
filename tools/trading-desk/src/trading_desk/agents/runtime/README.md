# trading_desk.agents.runtime

Runs one Claude Agent SDK call for any agent role, tells usage-out apart from other failures (spec 7.11), and writes the decision log (spec 7.14).

## Public API (`from trading_desk.agents.runtime import ...`)

- `run_agent(request, log, *, query=sdk_query, retry_delay_seconds=5) -> AgentResult`: one call with a wall-clock timeout, the JSON answer parsed and checked against `request.schema`. One retry on a transient error (HTTP 5xx, 529, `server_error`); a timeout is not retried, since a CLI silently waiting out a usage limit would hold the desk twice as long. Raises `UsageExhausted` (never retried), `AgentTimeout`, `AgentFailed` (`is_transient`), `BadAgentOutput` (`text`); all are `AgentError`.
- `AgentRequest(role, model, system_prompt, user_content, schema, packet_id, timeout_seconds, allowed_tools=())`; `AgentResult(output, call_id)`. Take `model` and `timeout_seconds` from `Settings.models`.
- `OutputSchema`: required key -> accepted type(s), e.g. `{"escalate": bool, "reason": str}`. The prompt names each key's JSON type (bool, str, int/float, list, dict). A JSON `true` never passes for `int`/`float`.
- `detect_usage_out(item) -> UsageOut | None` (`reason`, `resets_at`): a rejected `RateLimitEvent`, an `AssistantMessage.error` of `rate_limit`/`billing_error`, an error `ResultMessage` or `ResultError` with status 429 or limit wording. Status 5xx/529 never matches, nor does a rejected event whose `overage_status` is `allowed` (the call carries on as overage).
- `DecisionLog(logs_dir, secrets)`: append-only `decisions-YYYY-MM.jsonl`. `run_agent` writes one `kind: "call"` record per attempt (`call_id`, `packet_id`, `role`, `model` (`default` when none is named), `model_capped` (the ceiling's words, or null), `attempt`, `prompt_sha256`, `prompt_chars`, `output`, `error`, `orders_placed: null`). After sending orders, the caller appends them with `log_orders(call_id, packet_id, orders)`. Each on-demand research round of a decision is one `kind: "research"` record via `log_research(packet_id, record)` (agents.review). Every value in `secrets` (pass `Settings.secret_values()`) is masked as `***` before a line is written.
- `frame_untrusted(kind, data, note)`: frames outside text with `signal_untrusted` as `<untrusted_<kind>_content>`. `UNTRUSTED_RULE` is the matching system-prompt line; `run_agent` appends it to every system prompt.

## How a call runs

- The CLI runs isolated: `tools=[]` unless `allowed_tools` is set, `setting_sources=[]` (no user hooks or CLAUDE.md), `strict_mcp_config=True` (no MCP servers: not the repo's `.mcp.json`, `~/.claude.json` or claude.ai connectors), `verbatim_prompts=True` (the CLI never expands `@path` and the like in news, web and filing text), and `--settings {"autoContinueAtUsageLimit": false}` so it fails at a usage limit instead of waiting for the reset.
- A rejected rate-limit event raises `UsageExhausted` at once, so a later timeout is a plain `AgentTimeout`.
- The model is capped at the model ceiling on every attempt (`model_ceiling.py`, a byte copy of agentguard's; the ceiling file is read at each call, so a lowered ceiling applies to the next call).
- The prompt itself isn't logged, only its SHA-256 and size; the answer is.

## Verify against the real SDK (once, by hand)

From `tools/trading-desk`, one Haiku call (uses a little of the plan's allowance):

```
uv run --frozen python -c "import asyncio; from pathlib import Path; from trading_desk.agents.runtime import *; r = AgentRequest('triage', 'haiku', 'Answer the question.', 'Is 2 even?', {'answer': bool}, 'smoke', 120); print(asyncio.run(run_agent(r, DecisionLog(Path('.state/logs'), []))))"
```

Expect `AgentResult(output={'answer': True}, ...)` and one line in `.state/logs/decisions-YYYY-MM.jsonl`.

## Depends on

`claude-agent-sdk`, `signal-untrusted`, the standard library. No other trading_desk package.
