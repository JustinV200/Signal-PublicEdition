# models/settings

Settings > Models' own parts. `settings/sections/models` puts them in order: `StylePicker`, `SourceRows`, the ceiling and Main (`models`), `ModelTable`, `AdvancedPicks`.

- `useChoices(settings)` saves one field (POST `/api/models/choices`) and shows the reply until the state stream brings it. `useSave` words a failed one.
- `useCatalog(key)` reads the daemon's model list; `reload(true)` asks the server and the sign-in again. Nothing here sends a model server any request of its own.
- `sources/`: the source rows, the local server's address (`LocalAddress`), and their words (`sourceWords.ts`, which also says why a switch can't go off).
- `models/`: the list, its rows and the tier form. A save sends what the page showed, so a row changed since is refused.
- `advanced/`: the usage cap, a model per role (`roleWords.ts`) and the local building trial.

Abliterated models: `models/PinPart` (pin, check, approve, unpin) and `models/VariantChoice` sit on a model's row, `advanced/AblitGroup` holds what they may do, and `GrantQuestion` asks anything that gives one more (focus on the safe answer).

A model's name is the daemon's label; `modelNames.ts` shows one the list lacks as stored, or by its file name when it is a path. `roleOptions` and `nameOf` are also used by Settings > Named managers.

Depends on `api`, `state`, `ui`, `settingskit` and `models`' `modelTier` and `modelWords`.
