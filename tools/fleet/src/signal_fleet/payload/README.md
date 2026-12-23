# payload

What travels.

- `read_sources(text)`: backup's `sources --json`. `roots_of(paths, sources, keyforge)`: this
  PC's folders by part id (the same call on both PCs).
- `collect(paths, sources, keyforge, migration)`: the old PC's `Listing`; its bundles are at
  `bundle_path`, each entry's file at `source_path`.
- `going(paths, sources, keyforge)`: the going / not going rows.
- `Staging(paths, migration)`: the new PC's blobs, bundles and listing.
- `action_for(part, rel)`: the recipe table. A tool that gets a new sign-in, token or run-state
  file needs a row in `recipes.py`.

Depends on `gitwork`, `move`, `paths` and `link.wire`.
