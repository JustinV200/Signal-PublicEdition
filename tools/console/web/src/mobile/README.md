# mobile

The phone page (`mobile.html`, phase 1 of the mobile design): the console at phone width, for an owner who is away. Bottom tabs, a fifth being Rooms (`rooms/`: read and chat, once rooms are set up): Home (Away/Here, what needs you with Reply, Claude / Chat / Tasks / Voice at a glance, devices in words, the theme and High contrast switcher), Chat (message Claude, the replies, delivery and Retry, `Brief me`), Tasks (the task list with Reply) and Voice (Start / Stop and the feed). Every state is a word with a shape; colour only repeats it.

It is built from the desktop page's own packages (`api`, `state`, `status`, `markdown`, `scroll`, `time`, `ui`, `empty`, and the views' shared helpers through their `index.ts`), so the session, the event stream, the dedupe and every status wording are the desktop's. It never imports `views/setup`, `models`, `settings`, `shell`, `toolpages` or `keys` (`settingskit` holds what Home shares with Settings), so the phone bundle carries none of them. The local console server serves it at `/mobile.html`: open it in a signed-in tab (the session token is per tab), or with a login link's `#k=` key. `#v=chat` (or `tasks`, `voice`) opens on that tab.

- `main.tsx`: the entry: the token contract, themes and global styles, `mobile.css`, the saved look (`look`, the phone's own), the hash link, render.
- `mobile.css`: the token overrides (16px gutters and type, 48px controls).
- `shell/`: the store, the session gate, the status lines, the scroller and the tab bar.
- `signin/`: the signed-out state (in the app: signing in again by itself; in a browser: `console phone link`).
- `nav/`: the open tab (with back-button history), Chat's draft, Reply.
- `words/`: the tab words and the status lines in words.
- `home/`, `chat/`, `tasks/`, `voice/`, `rooms/`: the tabs.

Each folder has a `README.md` and an `index.ts`; folders import each other only through `index.ts`.
