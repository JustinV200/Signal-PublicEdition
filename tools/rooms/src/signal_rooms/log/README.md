# signal_rooms.log

The room's signed log: what an entry may say, and where entries are kept. Shapes and storage
only. Permission rules (U08), ordering (U07) and recovery (U09) build on this.

## Public API (`from signal_rooms.log import ...`)
- `validate_entry(body)`, `make_entry_body(op, EntryHeader, fields)`, `OPS`: a schema per op in
  spec 7.7. Envelope: `{room, parent, seq, ts, op}` plus the op's fields. `create` has no room or
  parent and seq 1. `reinstate` is the owner entry that reverses a kick; its optional `endpoint` re-binds the device the member had. `kick` and `leave` both record the
  leaver's `last_aseq` and `last_item` (the content cut-off). No entry carries a
  `role` field; roles come only from replaying the log.
- `transfer`, `step_down`, `leave` and `rotate_owner_key` take an optional `beside`: up to 512
  unique hashes, the last entry of each other branch the signer had seen, the owner's own first.
  `links_of(body)`
  (`entries/links.py`) is parent plus `beside`; sync sends and holds those before the entry. After
  a use of the owner's recovery code, an entry by that owner or code counts only if it is under
  the use, after it, or named by it (`log/recovery/voided.py`). Two uses side by side end the
  room (`log/recovery/contested.py`). A rotate may name a current member (a new PC), who keeps
  their membership and becomes owner. Accepted limits: a current manager's help, a key stolen
  after a commit made alone, a second owner device signing before it saw the hand-over, a restored
  backup using the code again.
- Joins carry a pass: `code_create` and `invite` commit a `pass_key`; `join_request` and
  `invite_accept` carry `pass_sig` over `{room, ref, joiner, endpoint, ts}`, checked by
  `log/rules/join_pass.py` (described in `log/rules/README.md`). Both also carry `mode`, the
  mode of the summary the joiner confirmed. `create` takes an optional `owner_name`.
- `LogStore(log_dir, room_id, verify)`: `load()`, `add(record)`, `get`, `hashes`, `children`,
  `heads`, `missing`. One file `<log_dir>/<hash>.json` per entry; forks' losers and orphans kept;
  duplicates ignored (also a second valid signature over a held body: the file keeps the first);
  tampered or renamed files are skipped on `load`, never trusted or deleted.
- `LOG_KIND`, `VerifiedRecord`, `VerifyRecord`: what the store needs from a signed record.
  Wire it with `functools.partial(signing.verify_record, kind=LOG_KIND)`.

## Depends on
`signal_rooms.checks` (field validators) and `signal_rooms.owner_only` (atomic writes). It does
not import `signing`: the verifier is passed in.
