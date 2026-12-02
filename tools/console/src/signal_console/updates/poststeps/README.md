# updates/poststeps

What runs after an update (or undo) moved the checkout: the post-steps of spec 7.3 step 4.

- `plan.py`: `plan_post_steps(changed_paths)` -> `PostPlan` (pure): tools whose `pyproject.toml` or `uv.lock` changed get `uv sync --frozen` (the console's own sync is flagged apart, since its files are in use while it runs), anything under `tools/console/web/` gets `npm ci` + `npm run build`, a change under `tools/audiohub/` restarts a running voice hub, and any other changed tool gets a "restart it" line.
- `run.py`: `PostSteps(repo_root, PostStepTools).run(changed_paths, log) -> bool` runs that plan, then `setup status` (the setup health check), then restarts the console through `PostStepTools.restart_console` when every step worked. With no restarter (the CLI) it logs how to restart by hand. A failing step is logged and the rest still run.
- `commands.py`: `run_command(argv, cwd, log)`, the blocking runner the real steps use (no shell, no window, Claude session variables removed). A step past `STEP_TIMEOUT_S` (15 minutes) is killed with its process tree and counts as failed.

Depends on `psutil` and `signal_console`'s `hub`, `launch`, `process_tree` and `setup_cli`.
