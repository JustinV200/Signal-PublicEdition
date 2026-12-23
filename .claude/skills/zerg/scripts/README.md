# zerg scripts

The helpers behind the steps in [../SKILL.md](../SKILL.md): checking the unit graph, the preflight, and the git worktrees units run in. Python 3.12 standard library plus git; pytest only for the tests. Every command prints one JSON object and exits 1 when its `ok` is false.

## Commands (`zerg.py`)

| Command | What it does |
|---|---|
| `check GRAPH` | Validates graph.json (see [../unit-graph.md](../unit-graph.md)) and prints the waves, or the problems. |
| `preflight GRAPH [--usage FILE] [--auto]` | Each unit's capped model and escalation target, a rough estimate, the usage gate (`go`, `confirm` or `refuse`) and the summary lines. |
| `worktrees GRAPH --base DIR --root DIR ID...` | Snapshots the base tree (uncommitted and untracked work included, on no branch) and adds a detached worktree per unit id. Makes sure git ignores the root. |
| `collect GRAPH --unit ID --worktree DIR --snapshot SHA --into DIR` | Copies the unit's changes into the base, or copies nothing and lists `outside` when it touched a path it doesn't own. |
| `cleanup --base DIR --root DIR` | Removes the git worktrees under the root. |

The estimate constants are rough and sit at the top of `preflight.py`. There is no cap on agents.

## Files

| File | Purpose |
|---|---|
| `zerg.py` | The command line. |
| `unit_graph.py` | Graph validation, ownership overlap and waves. |
| `preflight.py` | Models, estimate, usage gate, summary. |
| `unit_worktrees.py` | Snapshot, unit worktrees, collect, cleanup. |
| `model_ceiling.py` | Byte-identical copy of tools/agentguard's; its tests check it. Don't edit. |
| `conftest.py` | Test builders. |
| `test_unit_graph.py`, `test_preflight.py`, `test_unit_worktrees.py` | The tests. |

## Tests

```
uv run --no-project --python 3.12 --with pytest python -m pytest .claude/skills/zerg/scripts -q
```
