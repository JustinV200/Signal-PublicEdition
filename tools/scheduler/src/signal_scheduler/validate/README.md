# validate

The one validator every entry point uses (CLI, MCP server, console), whatever made the item. Errors come back as words keyed by dotted field path (`trigger.cron`, `limits.max_runs_per_hour`).

- `action_rules.py`: rules across fields: a `message_agent` item must be owned by `agent:<its agent>`, and a `tool_command` must name an entry of the allowed commands list (approval is checked at run time).
- **API:** `validate_item(item, ctx)`, `validate_trigger(trigger, ctx)`, `prepare_for_save(item, ctx)`.
- **Depends on:** `checks`, `items`, `triggers`, `actions`, `commands`.
