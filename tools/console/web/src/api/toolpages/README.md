# api/toolpages

The tool pages' requests and parsers (plan D10; the server side is `console/server/tool_pages` and `console/server/routes/tool_pages`).

- `getToolPage(tool, parts?, before?)`: `GET /api/tools/<tool>/page`. Each of `status`, `settings`, `activity`, `view`, `advanced` comes back as `{ok: true, data}` or `{ok: false, error: {error, fix, command}}`; a malformed part becomes a failed part, never a throw.
- `saveToolSettings(tool, values)`, `checkTool(tool)`, `sendToolChat(tool, text)`: the page's POSTs. `postToolAction(path, body)` and `getToolJson(path)` are for a group's own routes.
- `partError(words)` builds a failed part's error (for a whole request that failed).

The `view` and `advanced` data stay unparsed (`unknown`): the page that owns them parses them at its own boundary, with the field checks (`isDict`, `dictList`, `stringOr`, `numberOrNull`) this entry point re-exports from `../parseFields`.

Depends on `../client` (`request`), `../parseFields` and `../setup` (`parseHealth`, `parseSettings`).
