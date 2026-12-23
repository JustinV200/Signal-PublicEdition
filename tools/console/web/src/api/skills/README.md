# api/skills

Typed calls for the skills routes: `GET /api/skills`, `GET /api/skills/pending`, `POST /api/skills/import`, `/discard`, `/review`, `/approve`, `/make` and `/make/stop`. Every one is local-door only (the phone has none).

Public API (`index.ts`): `getSkills`, `getPending`, `importSkill`, `openReview`, `approveSkill`, `discardImport`, `makeSkill`, `stopMaking`, `parseReview` and the reply types.

`parseReview` keeps every file row: one it can't read says `this file can't be shown`, and the review is then incomplete (`digest` is `""`, so it can't be approved). A missing row count or digest does the same, and so does an odd `diff`: it has to be `null`, a non-blank `error`, or all three lists, with every added or changed path among the files.

Why not just `request()`: a refusal is a 409 whose body can carry a name `clash` (import) or a whole fresh `review` (approve, when the files changed since the review). `request()` keeps only the words, so `refusable.ts` reads the 409's body; a 401 and other failures behave as in `request()`. `approveSkill` posts exactly `{name, digest}`: the server reads only those two.

Re-exported from `api/index.ts`, so other packages import it from `../api`.

Depends on `api/client`, `api/token` and `api/parseFields`.
