# one_pc

Which PC may apply to jobs, so two PCs never do.

- `may_run(repo_root, state_dir, platform)`: None, or the words saying why this PC may not start a run. `tools/fleet/.state/away.json` stops any PC; `.state/runner.json` is this PC's claim or "let go". A Linux PC needs a claim; a Windows PC with no file runs as before.
- `take(repo_root, state_dir, no_other_pc, ask)`: `jobhunt runner take`. The owner types `no other PC applies`; after a move here the `--no-other-pc` flag isn't needed.
- `away_words(repo_root)`, `machine_id()`, `NOT_THIS_PC`.

The move tool writes "let go" (`{"v":1,"machine":null}`) on the old PC and deletes the file on the new one.

Depends on: `signal_jsonstate`, `jobhunt_tool.errors`.
