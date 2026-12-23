# gitwork

The move's git: snapshot a repository on the old PC without touching it, carry it as a bundle,
and check or fetch that bundle on the new one.

- `snapshot_repo(repo, migration, part)`: a `RepoInfo`, with loose work and stashes held by
  temporary refs under `refs/fleet/<migration>/`; `drop_temp_refs` removes them.
- `write_bundle`, `verify_bundle`, `fetch_bundle`.
- `run_git` and friends: no hooks, no prompts, no window, a fixed author and date.

Depends on `signal_fleet.move` (the shapes) and `signal_fleet.errors`.
