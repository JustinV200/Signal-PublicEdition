# checks

Small field checks shared by the triggers, the actions and the validator. Each returns error words a person can act on, or None.

- **API:** `CheckContext` (now, settings, time zone, config file, and when saving the stored items and the edited item's id, for the chain trigger's checks), `Errors` (field to words), `check_text`, `check_int`, `check_bool`, `check_known_keys`, `is_clock`, `CLOCK_FORMAT`.
- **Depends on:** `config`.
