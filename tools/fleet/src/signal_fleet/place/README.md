# place

Putting what arrived in its place on the new PC.

- `prepare(staging, listing, targets, paths)`: everything that can fail, before "ready". Returns
  `Prepared` (problems, checklist lines, configs kept aside) and saves it in staging.
- `place_all(staging, paths)`: follows the saved plan after the handover and returns every
  checklist line. Repeatable after a crash.
- The rules on their own: `translate_json`, `project_folder`, `config_stays_behind`,
  `merge_env`.

Depends on `payload`, `gitwork`, `move`, `paths` and `link.wire`.
