# skills/catalog

Lists every installed skill for Settings > Skills and the Home picker.

- Sources: the repo's `.claude/skills`, `~/.claude/skills`, and each plugin in `~/.claude/plugins/installed_plugins.json` (its `skills/` folder).
- Each row: `name`, `description` (one plain-text line, about 200 characters; tags, markdown marks, control and bidi characters removed), `summary` (the frontmatter `summary:` line, plain text of at most 120 characters, or the description's first sentence when there is none), `summaryFromDescription` (true for that fallback), `source` (`repo`, `user` or `plugin <id>`), `path`, `valid` (name matches `[a-z0-9-]{1,64}`), `unique` (no other skill and no passed-in command has the name) and `problem` (the reason in words, or "").
- A bad name is listed as invalid, never hidden. Symlinked or junctioned skill folders and files are skipped.
- Plugins set to false in `enabledPlugins` of `~/.claude/settings.json` are skipped (a missing key means enabled).
- Not covered: custom skill paths in a plugin's `plugin.json` (only `<install>/skills/` is read) and project-scoped plugin installs.

Public API: `list_skills(sources, command_names=())` (`read_skills` then `mark_skills`, for a caller that marks the same rows twice), `default_sources(repo_root, home)`, `SkillSource`; for the import (`skills/imports`), `NAME_PATTERN`, `parse_frontmatter`, `loose_name_reason` (`name_key.py`: refuses a frontmatter whose `name` a YAML reader could read differently), `SKILL_FILE` and `USER_SOURCE`. Stdlib only.
Served by `GET /api/skills` (door: local), `server/routes/skills/list.py`.
