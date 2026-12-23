# browser/rules

The Browser page's rules editor: which sites the browser may open and when it asks first, for the desktop, job runner and container profiles.

- Entry: `RulesEditor.tsx` (props `initial: RulesRead | null`, `onSaved`).
- Edits change only a draft (`useRules.ts`). The only writes are Save, Review and allow, and Put back the allowed rules, all `POST /api/tools/browser/rules`. The browser tool shows its Allow/Deny dialog on the PC when a change lets the browser do more.
- `model/` is pure: `rulesModel.ts` (types, the parser for `browser-rules show`, draft edits), `rulesProblems.ts` (entry checks), `rulesWords.ts` (headline), `rulesApi.ts` (read, save, try a pattern, and the words for a save's answer).
- Tool and file text is rendered as text; every state is a word with a mark, never colour alone.

Depends on `../../shared`, `../../../../api`, `../../../../state` and `../../../../ui`.
