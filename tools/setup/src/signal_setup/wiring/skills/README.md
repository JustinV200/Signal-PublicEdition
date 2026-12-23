# wiring/skills

Installs a tool's own skills (`tools.json` `skills`, shipped in `tools/<id>/skills/<name>/`) into the user's `~/.claude/skills/<name>/` while the tool is done and Active, and takes them out again.

- `install.py` `write_skills(root, plan, ledger, skills_dir) -> (ledger, notes)`: installs, refreshes or removes per skill, by the rule in the main README (Tool skills): only a copy that still matches the ledger's sha256 is ever changed or deleted.
- `hint.py` `skill_hint(root, tool, skills_dir)`: the `setup status` words (`not installed`, `out of date`, `can't be read`), or None.
- `files.py`: `tree_digest`, `copy_tree`, `remove_tree`, `is_link`, `SkillFilesError`. Every function refuses a link.
- `USER_SKILLS`: the target folder. Read it as `skills.USER_SKILLS` at call time so tests can patch it.

Depends on `registry`, `wiring.plan` and `wiring.ledger`.
