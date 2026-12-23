# rooms/shapes

The rooms daemon's replies (snake_case, unix seconds) turned into the JSON the page reads
(contract part 6: camelCase, ISO UTC text).

Pure functions. Nothing raises on odd data: a row without its id is dropped, and an unknown
enum takes the least permissive value. `names` is `{key: Named(name, key_short, key_full)}` from `names_of(view, ...)`; two members with one short key show the full one.

- **Names for people are cleaned, names for machines are not.** Paths, sharing rules, skill
  names and anything else the page sends back arrive exactly as the daemon has them. One that
  is unreadable or over the limit makes its row unusable, never shorter.
- **No local path reaches the page.** A file note, the relay error, `lastError` and a skipped-file
  reason that shows one is replaced whole (`fields.page_words`, over `rooms.local_paths`).
- **What a person approves is told whole or can't be approved.** `room_summary`, `skill_review`
  and `action_preview` each build the page's JSON, then say in the daemon's fields what it tells;
  `told.is_told` compares that with the reply. If it isn't all there, `hash` or `digest` is "" or
  `allowed` is False. A new field the page shows goes into both.
- `join_summary` also covers the reply around a join summary. A review file's `note` is left
  out only on a binary file.
- **A field these three replies gain makes them unusable** until it is told, or named as
  `NOT_SHOWN` because the page leaves it out on purpose. So a new field in the daemon needs a
  console change with it.
- **A room skill with a `problem` never reads as approved**, whatever its state says.
- `payer` returns None when it isn't whole.

## API (`signal_console.rooms.shapes`)

| Module | Functions |
|---|---|
| `fields` | `iso`, `line` |
| `people` | `person`, `people`, `member`, `known_person`, `names_of`, `Named`, `named`, `maybe_named` |
| [`room`](room/README.md) | `own_words`, `membership`, `is_unsettled`, `room_can`, `standing`, `your_mode`, `last_synced`, `history_rows`, `action_preview`, `dm_row`, `dm_request` |
| `join` | `join_state`, `room_summary`, `join_summary`, `join_request`, `join_code`, `invite_row`, `suggestion` |
| `thread` | `room_message`, `placed_time`, `seen_rows`, `working_asks`, `unread`, `typing_people`, `presence_rows` |
| `agent` | `agent_part`, `room_access`, `payer`, `payer_to_daemon` |
| `files` | `room_file`, `room_skill`, `skills_part`, `skill_review`, `held_deletes` |
| `settings` | `rooms_settings`, `member_relay`, `relay_limits`, `report_opt_in`, `member_report` |
| `code` | `linked_repo`, `code_work`, `code_warning`, `warning_of_event`, `waiting_share` |

Depends on `signal_console.rooms.ids`, `signal_console.actions` (`is_invisible`) and `signal_confirm` (`sanitize_text`).
