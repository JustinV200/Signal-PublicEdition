# repos/subagent_log

Reads one subagent's full log from Claude Code's own project files, for the Home transcript view. Read only.

- `find_subagent_log(session_id, tool_use_id, projects_dir=None)`: finds `<project>/<session>/subagents/agent-<id>.jsonl` through its `.meta.json` (`toolUseId` equals the tree's subagent id). Both ids are pattern-checked first; a missing or unmatched log gives `None`.
- `read_page(log, after=None, before=None)`: a page of up to `PAGE_BYTES` (192 KiB) cut on line boundaries. Reply: `found, kind, description, finished, size, start, end, has_earlier, prompt, entries`. `prompt` is line 1; `entries` never include it. `after` is a previous page's `end`; `before` is a page's `start`. A half-written last line is left for the next read. `ValueError` for both/negative offsets or an `after` past the end of the file.
- `entries.py`: `entries_of(record, offset)` makes `prompt`, `text`, `tool_call` and `tool_result` entries (plain text, long text cut with whitespace kept). Thinking is skipped.

Depends on: `repos.claude_projects`, `repos.subagent_transcripts` (shared patterns and folder names).
