# files

File versions, the room manifest and the room folder scanner (spec 7.9, U22). Depends on `content`, `checks`, `store`, `owner_only` and `signing`. The only thing written into the room folder is its marker, `.signal-folder` (`folder_mark/`).

## What it does

Each member's room folder is scanned every 2 s (the `files` worker). A local add, edit, delete or rename becomes one signed `file_version` item per changed path (a delete only once the brake lets it through: `brake/`). The accepted versions build a manifest (per path, conflict copies included: see "Two changes at once"). A per-room sync record (`<state>/rooms/<id>/files.json`) holds each file's last-synced time and stops the scanner re-signing content it placed itself.

## Public API (`from signal_rooms.files import ...`)

- `FileSync(room_id, folder, state, *, admission, clock, monotonic)`: `tick(content)`, `forget()`, `manifest(content)`, `view(content)`, `rows(content)`, `record_placed(version, st)`, `record_removed(key)`, `retired_copies(content)`, `look()`, `post_delete(key, content, entry)`, `brake`, `lock`.
- `rows` and `view` (manifest and a copy of the records) need no lock, so a list never waits for a scan or a copy; a file just posted may show as not synced for a moment.
- `RoomContent` protocol, `FileRow`, `SyncState`, `SyncRecord`.
- `version_fields`, `tombstone_fields`, `parse_version`, `FileVersion`, `FILE_VERSION`.
- `accepted_versions`, `build_manifest`, `ManifestEntry` (`copy_of`, `conflict`).
- From `signal_rooms.files.conflicts`: `settle`, `copy_path`, `with_copies`, `is_retired_copy`, `keep_replaced`.
- `check_rel_path`, `path_key`, `safe_room_path`, `open_regular(room_folder, rel)`, `scan_folder`, `is_executable`, `has_exec_bit`.

Open and Show of a synced file: `transfer/open_file.py`. `.doc`, `.xls` and `.ppt` can hold macros and still open: we rely on Office blocking them through the Mark of the Web.

## Item fields

`{"path", "sha256": hex|null, "size", "exec", "base": [item hashes, 0..8], "by": "member"|"agent", "agent"?}`. A delete is a tombstone (`sha256` null, size 0, exec false). A rename is a tombstone of the old path plus a new version with `base: []`. `base` holds item hashes (not content hashes), so a revert is still a new version.

## Decisions in short

- Path rules apply on every platform (`check_rel_path`); a path that fails is never scanned, posted or parsed.
- The room's own top-level files (`log/`, `intents/`, `chat.md`, `agent.md`, `room.json`, `source-of-truth.md`) never sync: each PC writes its own.
- Paths refuse both joiners (U+200C, U+200D), unlike chat text, since two paths that look the same but differ are the bigger risk: a file named with one never syncs and stays on its owner's disk, and this can't be loosened quietly, as older installs would refuse the path.
- Path key = NFC with each segment casefolded. A case-only rename is one version on the same key.
- Manifest: see "Two changes at once". An edit or delete names what we had plus every other head with the same content; a file made again after a delete names the delete.
- The sync record, not the manifest, decides what is a local edit.
- A file that differs from its record but matches a version we placed or posted right before a crash is adopted, not posted again (`decide_unrecorded`). Never a losing head: putting a conflict copy's text over the file is a choice, and is posted.
- A record belongs to one membership (`sync.admission_of`) and one folder (device, file index and marker). See "When the record starts fresh".
- No tombstone without proof of absence: a missing folder or an unlistable subfolder deletes nothing; unreadable or changing files are skipped this tick.
- The scanner posts only when `can_post(room, "file_version")` (Full trust). `can_manage_shared_files` doesn't gate file versions yet (TODO for U39 in `content/rules.py`).

## Two changes at once

One version keeps the path on every PC; each other version with different content appears on every PC as `plan (conflict from K7Q4-MZ2A, 1a2b3c4d).txt`, an ordinary file to edit, copy from or delete. Nobody posts the copy: every install works it out from the versions it holds (`conflicts/`).

- A head is a version no same-path version names in `base`. The highest rank wins: an edit ranks as the highest `ts` of itself and what it was made from, a delete only as what it deleted (ties: lowest item hash). So an edit on the winner beats the earlier loser whatever the clocks say, an edit beats a delete made at the same time, and deleting the winner doesn't bring the loser back under the main name.
- A losing version's bytes never leave a disk before its copy is on it (`transfer/place.py`). A copy nobody needs any more (its author made a newer version) is removed if untouched.
- What a sync step replaces or removes is also kept in `<state>/rooms/<id>/replaced/`, for 30 days or 2 GB, on that PC only: an editor still showing old text can save over a newer version, and the newer text is there.

Accepted limits:

- No automatic merge.
- A file `a` on one PC and a folder `a/` on another, made at once: both stay where they are, and the other name waits with a note until someone renames one.
- A version whose bytes nobody online has keeps its path waiting; edits made there become copies. Use another name.
- A member who dates a version far ahead wins that path once; the honest version is a copy, and an edit on top of the winner wins again.
- Someone who takes a copy's exact name on purpose can hide that copy.
- Two people autosaving one file at once can leave several copies.
- A copy inside `skills/<name>/` changes the skill, so it needs approving again; a skill with a live copy doesn't run.
- Versions of a kicked member that the log rejects are taken off the disk or left as plain local files, not saved as copies.
- An edit its own author overwrites before anyone fetched it is gone.
- Replaced files are kept for 30 days or 2 GB, on that PC only.

## When the record starts fresh

**Invariant: a delete is posted only if this same folder, under this same admission, was scanned with the file present, and nothing since then interrupted our membership or the folder.** (A file transfer placed counts as present.)

A kick or room end voided before the worker ever saw us out interrupted nothing: nobody was told they were out, so files deleted meanwhile were deleted as a member and are posted. **Accepted limit:** if we were out, a file was deleted and the void arrived all before the worker saw us out (a gap of about 5 to 7 s: the admin worker's 5 s status check plus the 2 s scan), that delete is posted too; the delete brake (`brake/`) catches the mass case.

 A missing file with a record reads as a delete for everyone, so the record is dropped, and no delete is posted, when:

- our membership changed: leave (even a voided one), a placed kick, rejoin or reinstate (`admission_of`);
- the files worker sees the room `removed` or `ended` (a kick or room end, also one voided later);
- the room folder is missing, or is not the one the record describes: moved and replaced, recreated or restored from a copy (also onto a reused inode: a copied marker is a new file, see the table), another disk;
- the marker is missing, unreadable or unwritable, or a link or folder has its name. While it can't be read or written, none of our changes are posted; others' new files still arrive, but their updates to files already here are refused;
- anything touched the marker (chmod, chown, a tool rewriting it): its ctime is part of the folder's name. That is a fresh start, never a delete;
- `files.json` is missing, unreadable, or from before records named their folder.

Selecting everything in the folder and deleting it keeps the hidden marker, so those deletes are posted. Removing the marker too makes the files come back.

### What else could make a different folder look like the recorded one

| Case | Verdict |
|---|---|
| Backup, `cp -a`, rsync, tar or robocopy restore that writes the marker anew | Covered: the marker is a new file. On Windows its file index differs (a copy can keep the change time); on Linux a copy can't set the ctime |
| Mirror restore into the same folder (`robocopy bak folder /MIR`, `rsync -a --delete`) | **Accepted:** the marker is left as it is, so files newer than the backup are posted as deleted. The delete brake (`brake/`) holds a mass one (20 or more that are at least half the files); a smaller one can't be told from a person's deletes |
| Another folder bind-mounted or linked over the room folder | Covered: it has no marker, or another one. The same folder by another route is the same files |
| Network drive with constant or zero inodes | Covered while the ctime is real; **accepted** where a copy also keeps the creation or change time |
| FAT or exFAT, where a copy keeps the creation time and may reuse the slot | **Accepted** |
| Snapshot rollback or disk image of the room folder's volume alone | **Accepted:** the marker comes back exactly, so files newer than the snapshot are posted as deleted |
| VM or whole-disk restore, state folder included | Covered: record and folder roll back together, then follow the room again |
| A subfolder that is its own mount, unmounted or rolled back | **Accepted:** only the room folder is marked |

The room's files are then fetched again. Files already in the folder at that first scan are handled so:

| The file's content | What happens |
|---|---|
| The room's current version | Adopted silently |
| An older version of the same path | Recorded as that version, not posted; transfer then updates it (or removes it, if the room deleted it) |
| Nothing the path ever held | Posted as a new file with no base (or with the delete as base): it usually becomes current and the other version becomes a conflict copy |
| Anything, before the room's file history has arrived | Treated as the last row: there is no "first sync done" signal to wait for. Rejoining with the copy kept still has the old items |

Files that appear after that first scan are ordinary edits, old content included.

## For U23 (transfer)

See `transfer/README.md`. Rules it keeps: hold `FileSync.lock` while placing a file, then `record_placed(version, st)` (or `record_removed(key)`); call `safe_room_path` before every write and `open_regular` to serve; never create links or set exec bits; write `.signal-part-*` temps then `os.replace`. Never take `FileSync.lock` in a sync handler (the scanner takes it before the room lock).

## For U13a

Publish a component `"room_content"` that satisfies `RoomContent`: it owns the per-room `RoomItems`, `LogView`, the signing key, the endpoint and the room lock. `post` raises `ItemError`; `accepted` returns `(record, fields)` for accepted items of one type whose fields we hold. Until it exists the files worker does nothing.
