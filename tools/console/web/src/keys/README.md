# keys

`keyRoutes.ts` holds the one key decision the new shell's Home and ChatBox route, free of the DOM: `sendsToInput` sends any printable key but Space to the input unless focus is in a text-like input, a textarea or a select (a checkbox or radio doesn't count; so after clicking a button or tab, typing carries on in the input, while Space and Enter still press the focused control). The shell's own shortcuts live in `shell/keys`.

Public API: `index.ts`. Depends on nothing.
