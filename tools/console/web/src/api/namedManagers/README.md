# api/namedManagers

The managers the owner set up (Settings > Named managers): `getNamedManagers` (`GET /api/named-managers`), `saveNamedManager` (resolves with the manager as stored), `deleteNamedManager`, `openNamedManager` (resolves with the agent's id) and `restoreNamedManagers` (a damaged file). A row the parser doesn't understand fails the whole read, so no manager silently goes missing.

Depends on `api`'s `client` and `parseFields` only.
