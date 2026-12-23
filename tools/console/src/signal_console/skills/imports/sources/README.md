# skills/imports/sources

Where an import comes from, and the step they all end with. `folder.py` (a local folder), `git.py` (a shallow, hardened clone of an https URL), `admit.py` (name the skill, check it, quarantine it) and `names.py` (the name and SKILL.md rules, run again at Approve). The rules they keep are in `../README.md`.

Public API (`__init__.py`): `ImportRequest`, `import_folder`, `import_git`, `admit`, `refuse_more_than_a_skill`, `skill_text`, `check_url`, `GitRunner`, `run_git`.

Depends on `skills/catalog` and `skills/imports` (`commands`, `limits`, `snapshot`, `words`).
