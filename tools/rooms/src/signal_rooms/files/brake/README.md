# files/brake

A mass delete in a room folder waits for a person's OK before it reaches everyone. Depends on `files` (`changes`, `walk`, `sync_state`, `version`) and `signing`.

## The rule

A file is **missing** when it is in the room's sync record, not on disk, in a folder we could list, and not excused as a rename.

1. **Episode.** It starts at the scan where the first file goes missing and ends when nothing is missing any more, whether the files came back or their deletes were posted. At its start the brake notes the **baseline**: the files that are in the room then (recorded before anything that scan changed, and not deleted by anyone). It never grows, however many files the room gains, and it shrinks as files leave the room: ones whose delete goes out (a finished rename's new name takes its place) and ones another member deletes.
2. **Quiet.** No delete goes out until 10 s have passed with nothing new going missing (a file that returns and goes again is new). With fewer than 20 missing, a file missing for 60 s goes out without the quiet. With 20 or more there is no such way out.
3. **Hold.** While 20 or more files are missing and they are at least half of the baseline, each one that has been missing for 10 s is held, quiet or not. The younger ones wait, neither held nor posted, until they return or come of age, so a rebuild or branch switch that puts them back asks nothing. While a held file is missing from a folder we can list, every file that goes missing joins the hold.
4. **Held stays held** until the file returns, somebody else deletes it in the room, or the person says yes to a list that showed it. Fewer left than it took to hold them changes nothing.
5. **Saved.** The baseline and the held keys are in the room's `files.json` (`baseline` and `held`, lists of path keys; absent means no episode). After a restart, held files still missing are held at once, an episode goes on with its baseline, and all clocks start again. If the saved values are damaged, every file missing at the first scan is held when there are 20 or more, whatever half says.
6. **Taken names** (a new file or folder now sits where a recorded one was, or needs its parent): the same rules, no way round them. The new file isn't posted until those deletes have gone out. Other new files are.

**Renames don't count:** a missing file whose content (sha256 and size) showed up at a new path in the same scan, one new path per missing file, only while that path stays. Its delete goes out 10 s after it went missing.

**A yes covers one list.** The count and digest (path and the room's item of each) must name the list as shown. It is posted in turns of at most 1 s, so scans aren't stalled; each file is checked again (still missing, still held, same item) before its delete is signed. It stops after 6 s, or at a disk error once something has gone; what is left stays held and `sent` says how many went. Files that weren't on the list stay held or are judged on their own.

## Public API (`from signal_rooms.files.brake import ...`)

- `DeleteBrake(clock)`: `judge(Sighting)`, `held`, `is_held(key)`, `posted(keys)`, `pause()`, `reset()`, `restore(memo)`, `memo`.
- `HeldList` (`items`, `keys`, `digest`), `HeldDelete`, `SETTLE_S`, `PATIENCE_S`, `HOLD_MIN`.
- `forget_deleted`, `name_blocker`, `post_due`: the scanner's steps (`FileSync.tick`).
- `send_held(sync, content, count, digest)`; raises `HeldError`.

## Accepted limits

- A delete slower than about 20 files a minute goes out.
- A delete that pauses for 10 s or more while under half is gone goes out in those parts, and each later part is measured against what was left (one huge file in the middle of a move, say).
- Adding the new files first and then deleting under half of the folder goes out.
- A restart within 10 s of renaming a big folder forgets the pairing, so the rename is held and asks. Safe, and a yes answers it.
- Renaming a big folder and then undoing it, or renaming it again, within 10 s is held and asks, and so is copying a folder first and deleting the original later. Neither clears by itself. Safe, and a yes answers it.
- A large room needs several yeses: one stops after 6 s (1,000 files took one yes; 5,000 take about three or four).
- Restore brings back only what another member holds; a file nobody fetched yet is gone unless you put it back yourself.
