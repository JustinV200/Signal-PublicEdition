# checklist/

What the owner still has to do by hand on the new PC.

## Public API

- `old_lines(...)`: the lines only the old PC can know, sent with the listing.
- `Found`, `build(found)`: the whole list, in order. `rewrite(paths, items)` saves it and keeps
  the ticks already made.
- `load(paths)`, `open_items(paths)`.
- `walk(paths, ask, say, turn_on_tool)`: `fleet checklist`. Ticking a tool's last config line
  turns that tool on.

No line holds a secret value.

## Depends on

`move` (`Note`), `paths`, `tools`.
