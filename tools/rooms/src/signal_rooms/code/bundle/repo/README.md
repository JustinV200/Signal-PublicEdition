# code/bundle/repo

Git work on one clone for WIP bundles. Every git call goes through `code.git.run_git` (hooks off).

## API

- Sender: `create_bundle(repo, ref, out_dir) -> Offer` (one commit on one parent, one ref, one
  prerequisite, at most 50 MB), `read_chunk(out_dir, repo_id, commit, offset, length)`,
  `prune_out(out_dir, keep)`.
- Receiver: `store_bundle(repo, fingerprint, offer, path)` writes **only** objects and
  `refs/signal/peers/<fingerprint>/wip`; `read_header` and `check_header` (one ref at the offered
  commit, one prerequisite that is the offered base, no capability beyond the object format);
  `fetch_remote(repo)`; `has_commit`, `resolve_ref`, `peer_ref`, `rebuild_ref`.
- `prune_peer_refs(repo, allowed)` deletes the peer and rebuild refs of fingerprints not allowed.

Names inside a bundle are never used: the fetch is `+<commit>:<our ref>` by object id. After the
fetch the commit must have exactly the offered base as its only parent, else the ref is deleted.

Depends on `code.git`, `code.repos`, `code.snapshot` and `code.bundle.model`.
