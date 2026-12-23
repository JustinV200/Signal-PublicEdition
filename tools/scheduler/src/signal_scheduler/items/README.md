# items

The scheduler item: which fields a caller writes, who may own or create one, new ids, and the one-line summary used by `list` and `show`.

- **API:** `EDITABLE_FIELDS`, `REQUIRED_FIELDS`, `is_owner`, `is_creator`, `new_item_id`, `summarize`.
- **Depends on:** `triggers` and `actions` (for the summary's words).
