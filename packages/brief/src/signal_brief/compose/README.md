# signal_brief.compose

- `compose(paths, kind="general", *, now) -> Brief`: entries past the bookmark plus every open, non-stale wait, in section order, then priority, then newest. Stale waits (`upkeep.is_stale`) go in `Brief.stale`, newest first, and are left out of the id. Snoozed waits (`upkeep.is_snoozed`) go in `Brief.snoozed`, soonest wake first, likewise out of the items, id and counts. `Brief.id` is `b-<hash>` of the kind and covered refs and seqs. `Brief.needs_you` counts the open non-stale waits. Only the general brief exists in phase 1.
- `render_model(brief, max_chars=6000, titles_only=False)`: the data for one `untrusted_brief_content` frame, at most `max_chars` framed (the prompt hook uses refs and titles in 2,000).
- `render_text(brief, max_chars=6000)`: markdown for a terminal, ending with "N stale waits not shown (brief stale)." when there are stale waits, and "N snoozed waits not shown." when any are snoozed (the model data has `snoozed`).
- Each returns a `Render` with `body`, `shown` and `cut`, cut from the lowest-ranked end.

Depends on: `log`, `upkeep`, `signal_untrusted`.
