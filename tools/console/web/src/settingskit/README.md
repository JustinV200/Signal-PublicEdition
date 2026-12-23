# settingskit

The pieces Settings' sections share with the phone's Home.

- `Section.tsx`: a titled group under the shared `.view-header` line (an `h2` HUD title, its words, its buttons on the right).
- `InlineConfirm.tsx`: the in-place y / n question (`input`'s `ConfirmLine` taking y, n and Esc itself) that Full auto and Undo last update share.
- `FullAutoSection.tsx`: the switch for local full auto (`POST /api/full-auto`); turning it on first asks a y / n question saying nothing will ask before it runs, purchases, sends and deletes included. The state shown is the store's, from the `full_auto` events.
- `section.module.css`: spacing and the `meta`, `buttons`, `field` classes, exported as `sectionStyles` so the sections reuse them.

The phone must not import `settings/` (its eager section glob would pull every section into the phone bundle), so this package holds what both need.

Public API: `index.ts` (`FullAutoSection`, `InlineConfirm`, `Section`, `sectionStyles`). Depends on `api`, `state`, `input` and `ui`.
