# signin

The desktop page's (`app`) signed-out page (the phone page has its own, `mobile/signin`): the app name, the server's reason (`That login key is wrong, used or expired.` reads differently from `Not signed in.`) and the `console open` command with Copy (`ui`'s `OpenCommand`). `state` retries the login on hashchange and window focus.

- `SignIn.tsx`: the page.
- `signin.module.css`: its column (the worded cause is the global `warn-cause` class in `styles/base.css`).

Public API: `index.ts` (`SignIn`, and `asSentence`, the reason as a sentence, which `mobile/signin` reuses). Depends on `api` (`NOT_SIGNED_IN`), `state`, `status` (`APP_NAME`) and `ui`.
