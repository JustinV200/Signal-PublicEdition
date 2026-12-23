# cli/skills

`console skills ...`, the skills commands.

- `propose_command.py`: `console skills propose <folder> [--name N] [--replace]` posts the folder's absolute path (links are not resolved, so the server refuses a link) to the running console's `/api/local/skills/propose`. The folder waits under Not approved in Settings > Skills until the user approves it in the desktop dialog. A refusal (a taken name, a link, the size cap) prints the server's words and exits 1; with no console it says to run `console open`. The make-skill skill runs it. Never installs anything.

Public API: `add_skills_parser`, called by `cli/main.py`. Depends on `signal_console.local_api` and `signal_console.paths`.
