# history

The run history, `.state/history.jsonl`: one run per line (time, item, trigger, result, reason), trimmed by age and size from config.

- **API:** `append_run`, `read_runs`, `trim_history`, `DEFAULT_READ_LIMIT`.
- **Depends on:** `config`, `store` (file lock, atomic write).
