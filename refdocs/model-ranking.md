# Model ranking

Source of truth for reviewer tiers (spec 7.17). Tiers as of 2026-12-14.

**Rule:** a reviewer's tier must be equal to or higher than the implementer's. Tier 1 is strongest. Models in the same tier count as equal. A model with no tier can't review work from a ranked model.

**Claude order is fixed:** Haiku < Sonnet < Opus < Fable. The table keeps it even where a benchmark puts two of them close together.

**Adding a model not listed:** the user enters a tier by hand on the Tools page, or a research agent works out the tier from benchmarks and sources and adds a row with a reason. A research-agent row has status `agent-ranked` until the user confirms it.

**Method:** mainly the Artificial Analysis (AA) Coding Agent Index v2.1 and Cognition's FrontierCode 2.0 board (FC), with Terminal-Bench (TB) and the Arena Coding Index as backups. SWE-bench Verified isn't used (saturated, harness-dependent). Rows marked **(?)** are weakly sourced, have an unconfirmed model id, or have a guessed tier.

**Older versions:** only current models are listed. An older version of a listed model sits one tier below its successor unless it has its own row. Deprecated models are left out.

| Model id | Provider | Tier | Reason | Source | Status |
|---|---|---|---|---|---|
| `claude-fable-5-2` | Anthropic | 1 | Leads FC 2.0 at 50.2%; top Claude tier | https://cognition.com/blog/frontier-code-2.0 | confirmed |
| `claude-mythos-5-2` (?) | Anthropic | 1 | Mythos-class sibling of Fable at the same price; limited access, no public coding scores found | https://platform.claude.com/docs/en/about-claude/models/overview | confirmed |
| `claude-opus-5-5` | Anthropic | 2 | FC 2.0 47.3%, second only to Fable; below Fable by the Claude order | https://cognition.com/blog/frontier-code-2.0 | confirmed |
| `claude-opus-5-6` | Anthropic | 2 | Released 2026-12-21; tier carried over from 5.5 by the fixed Claude order, no independent benchmark checked yet | https://platform.claude.com/docs/en/about-claude/models/overview | agent-ranked |
| `gemini-4-neon` (?) | Google | 2 | Google's coding model; AA index 58.64, #1 but only 0.17 ahead of Fable 5.2 (within noise); measured FC-AA 2.0 43.0% (46.2% is Google's figure) | https://www.orcarouter.ai/blog/gemini-4-neon-coding-agent-index | confirmed |
| `gpt-6.3-astra` (?) | OpenAI | 3 | Newest OpenAI flagship; AA index 55; FC 2.0 44.1%, level with 6.2 Astra | https://artificialanalysis.ai/articles/gpt-6-3-astra-new-number-two-intelligence, https://benchlm.ai/benchmarks/frontiercode-2 | confirmed |
| `gpt-6.2-astra` | OpenAI | 3 | AA index 53; FC 2.0 44.2% | https://forklog.com/en/openai-launches-gpt-6-2-astra-and-sol/, https://cognition.com/blog/frontier-code-2.0 | confirmed |
| `gpt-6.2-sol` | OpenAI | 3 | AA index 49; per OpenAI, within 0.5 of Astra on FC 2.0 | https://forklog.com/en/openai-launches-gpt-6-2-astra-and-sol/ | confirmed |
| `gemini-4-carbon` (?) | Google | 3 | FC 2.0 42.6% | https://cognition.com/blog/frontier-code-2.0 | confirmed |
| `claude-sonnet-5-5` | Anthropic | 3 | FC 2.0 42.2%; below Opus by the Claude order | https://cognition.com/blog/frontier-code-2.0 | confirmed |
| `claude-sonnet-5-6` | Anthropic | 3 | Released 2026-12-21; tier carried over from 5.5 by the fixed Claude order, no independent benchmark checked yet | https://platform.claude.com/docs/en/about-claude/models/overview | agent-ranked |
| `swe-2.1` (?) | Cognition | 4 | Cognition's own coding model; FC 2.0 41.3%, just under Sonnet 5.5 | https://benchlm.ai/benchmarks/frontiercode-2 | confirmed |
| `kimi-k3.1-pro` (?) | Moonshot | 4 | AA index 49 and TB 4.1 67 (Kimi Code CLI), but FC 2.0 only 19.9% | https://artificialanalysis.ai/agents/coding-agents/comparisons/kimi-code-cli-vs-zcode, https://benchlm.ai/benchmarks/frontiercode-2 | confirmed |
| `gemini-4-hydrogen` (?) | Google | 4 | FC 2.0 38.9% | https://cognition.com/blog/frontier-code-2.0 | confirmed |
| `grok-4.7` (?) | xAI (SpaceXAI) | 4 | AA index 42 (Grok Build harness); FC 2.0 28.9% | https://artificialanalysis.ai/agents/coding-agents/grok-build, https://cognition.com/blog/frontier-code-2.0 | confirmed |
| `claude-haiku-5-5` | Anthropic | 4 | FC 2.0 28.9%, equal to Grok 4.7; below Sonnet by the Claude order | https://cognition.com/blog/frontier-code-2.0 | confirmed |
| `qwen4-max` (?) | Alibaba | 4 | TB 4.0 48.5% (tracker, not AA); Arena Coding Index #27 of 77 | https://aireleasetracker.com/compare/minimax/minimax-m4/qwen/qwen4-max, https://arena.ai/leaderboard/agent/code/models/qwen4-max-xhigh-lm5r | confirmed |
| `minimax-m4` (?) | MiniMax | 4 | TB 4.0 44.95%, close to Qwen4-Max (tracker, not AA) | https://aireleasetracker.com/compare/minimax/minimax-m4/qwen/qwen4-max | confirmed |
| `glm-5.3` (?) | Zhipu (Z.ai) | 4 | Beats Kimi K3 on TB 3.0 (28.3 vs 17.4); near-ties it on NL2Repo (58.0 each) and TB 2.1 (88.2 vs 88.3) | https://www.mindstudio.ai/blog/glm-5-3-coding-benchmarks/ | confirmed |
| `muse-wonder` (?) | Meta | 5 | Meta's proprietary Muse model; FC 2.0 25.3% in Muse Code | https://benchlm.ai/benchmarks/frontiercode-2 | confirmed |
| `gemini-4-argon` | Google | 5 | First Gemini 4 model; FC 2.0 27.6% | https://cognition.com/blog/frontier-code-2.0 | confirmed |
| `deepseek-flash` (V4.1 Flash) | DeepSeek | 5 | Replaced the retired V4-Pro; FC 2.0 20.2%; Arena Coding Index #33 of 77 (1,122) | https://cognition.com/blog/frontier-code-2.0, https://arena.ai/leaderboard/agent/code/models/deepseek-v4.1-flash-20261017-max-wzul, https://deepseek.com/en/news/deepseek-v4-1-flash/, https://thenextweb.com/news/deepseek-v4-1-flash-launch-v4-pro-retired-price-cut | confirmed |
| `gpt-6.1-terra` (?) | OpenAI | 5 | Current fast, efficient Codex model; no coding benchmark found, tier is a guess | https://learn.chatgpt.com/docs/models | confirmed |
| `gpt-6-luna` | OpenAI | 5 | OpenAI's cheap tier; FC 2.0 22.7% | https://cognition.com/blog/frontier-code-2.0 | confirmed |
| `mistral-large-4` | Mistral | 5 | Open-weight MoE flagship; FC 2.0 19.7% | https://cognition.com/blog/frontier-code-2.0 | confirmed |
| `mistral-medium-3-5` (?) | Mistral | 5 | Replaces Devstral 2 in Vibe CLI; only score is SWE-bench Verified 77.6%, which this method doesn't use, so the tier is a guess | https://mistral.ai/news/vibe-remote-agents-mistral-medium-3-5 | confirmed |
| `grok-build-0.1` (?) | xAI (SpaceXAI) | 5 | Fast, cheap agentic coding model; xAI publishes no benchmarks | https://grok.com/news/grok-build-0-1 | confirmed |
| `meta-models/Muse-Spark-Open-816B-A42B` (?) | Meta | 6 | Meta's current open-weight model (Oct 2026); FC 2.0 only 6.5% | https://research.meta.ai/blog/muse-spark-open, https://benchlm.ai/benchmarks/frontiercode-2 | confirmed |
