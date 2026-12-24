# Signal console: design spec

Build contract for `tools/console/web`, the desktop page and the phone page (`mobile.html`) of the console: a front end to the owner's agents (main and its managers, run by the sessions daemon). Typed messages go to the agent shown on Home (`POST /api/agent/send`), buttons run directly in the console server, and otherwise the UI only reads status. The look is a theme plus High contrast (sections 3 and 4); the per-page designs are in the specs listed at the end.

## 1. Concept

Quiet Desk by default: a calm desk of sheets, one agent conversation at the centre and each tool a tab of its own. Usability beats the look: everything clickable is a bordered button or tab with a plain verb label, anything inert is plain text with no hover, and a button that cannot work is disabled with its reason (a tooltip, never a caption that moves the layout). State is always words plus a shape, never colour alone.

## 2. Layout (desktop)

One column, `.frame` wide, centred. Rows: the header, the band, the page.

- **Header** (`shell/header`): a title row (the brand, `FULL AUTO` while full auto is on, the connection words, Claude's usage for the windows ticked in Settings > Advanced, Help) over the tab row.
- **Tab row** (`shell/tabs`): Home, then each tool that is set up, Active and has Show tab on and a page, then Settings. A roving-tabindex tablist; each tab has status words (Home's `1 needs you` / `2 new`).
- **Band**: empty unless the server-down notice, Help or the tour bar shows; it sits outside the scroller.
- **Page** (`main`): Home, a tool's page or Settings; a switch fades the new page in and opens it at its top.

### Mobile

`mobile.html` (`src/mobile`) is the same console at phone width (designed at 360px), for an owner who is away. It reuses this spec's tokens, components and words; only the layout differs, and usability beats the look:

- One column in a 75ch frame with 16px gutters; 16px body type; every control at least 48px (`--control-height`), set in `src/mobile/mobile.css` over the desktop tokens.
- Top: status only, two lines: the brand (radar mark and `Signal`) with the `FULL AUTO` badge while full auto is on, the away state while not Here, the PC link with its shape (`● Connected to the PC`, `◐ Connecting to the PC…`, `○ No update for 25s` with Refresh, `! Can't reach the PC · trying again in 8 s` with Refresh), then Claude (`Claude · working 0:42`, `○ No Claude session`, `○ Claude session closed`, ending `(last known)` while stale).
- Bottom, in thumb reach: four 56px tabs (Home, Chat, Tasks, Voice), each a shape, a word and its status words (`2 new`, `2 need you`, `running` / `stopped`); the open one is filled, bold, barred on top and `aria-current`. Chat's quick asks (`Brief me`, `What needs me?`), message box, `Stop & send` (while the shown agent is mid-turn) and Send sit just above them, all to the shown agent; with an empty box Send waits, its quiet reason `type a message first` a tooltip only.
- Chat uses the desktop's message frame (`MessageFrame`, see Home in section 5), and replies use the theme's text face (inline code keeps `--font-mono`). Code blocks and tables scroll inside their own box; the page never scrolls sideways.
- Theme: the same themes and High contrast switch as the desktop (section 4), but the phone's own pick: it starts as the desktop's, then neither changes the other.
- Full auto: Home ends with Settings' FULL AUTO section (settingskit), the same switch and the same warning before it turns on.
- Left on the PC: tool pages, the whiteboard's boards and calibration, the camera, model pickers, setup, the console's health rows and the keyboard shortcuts.

## 3. Typography

The theme sets the faces (`--font-text` for body text, `--font-display` for names and titles, `--font-mono` for code); Quiet Desk bundles Atkinson Hyperlegible Next and Bricolage Grotesque in `public/fonts/quiet-desk/` (SIL OFL) and uses the system monospace for code. `tabular-nums` everywhere. Form fields (`input`, `select`, `textarea`) take the app font through one `font: inherit` rule in `base.css`, and inline code (`code`, `kbd`, `samp`) takes `--font-mono`, never the browser's Arial or Consolas.

| Use                                               | Size                                                                     | Weight                          | Line height                |
| ------------------------------------------------- | ------------------------------------------------------------------------ | ------------------------------- | -------------------------- |
| Body, input, feed                                 | 14px (16px at 4K)                                                        | 400                             | `--row`: 22px (25px at 4K) |
| Header, buttons, timestamps, message heads, hints | 13px (14px at 4K)                                                        | 400 (`you`, primary button 600) | `--row` (inherited)        |
| Markdown h1 / h2 / h3+                            | body +2 / body / body (16 / 14 / 14px; 18 / 16 / 16 at 4K); h2 uppercase | 600                             | 1.4                        |
| Code block                                        | 13px (14px at 4K)                                                        | 400                             | 20px                       |

The body line height is the whole-pixel `--row`, so text rows land on the HUD grid (`--grid-size` is two rows). Spacing tokens `--sp-1` to `--sp-7` (2, 4, 6, 8, 12, 16, 24px) are for vertical spacing in new and touched CSS; horizontal spacing uses whole `ch`. `--radius` is 3px, `--tracking-label` 0.1em, `--tracking-heading` 0.06em (markdown h2s), `--label-col` 15ch.

## 4. Colour tokens

Superseded by the phase 2 themes (plan D14): the look is a theme picked in Settings > Appearance (Quiet Desk by default) with a High contrast switch, saved through `/api/settings/appearance` and set as `data-theme` and `data-contrast` on `<html>` (the console server also writes them into the page as it serves it, so the first paint is already the saved look). Literal colours live only in the theme files (`styles/themes/*.css`); every other style uses the token contract in `styles/tokens.css`. See `src/styles/README.md` for the contract and the contrast rules (4.5:1, 7:1 with High contrast), which `tests/styles/tokens.test.ts` checks for every theme.

The token contract (every token, its role, what High contrast overrides, and the contrast pairs the tests check) is in [src/styles/README.md](src/styles/README.md); each theme's values are in `src/styles/themes/`.

**HUD labels** (`.hud-label`): view titles, readout keys and the sign-in page's app name are 13px, uppercase, 600, letter-spaced 0.1em, in `--accent` with a 6px glow. Body text never glows.

## 5. Pages

- **Home** (`shell/home`): the agent tree beside one sheet: the agent's head (Start / Restart / Clear), a scrolling body, and the composer. The body holds the pinned stack (every waiting approval, the open question, then the brief's Needs you list) above the log. The log shows only the shown agent's rows, day dividers, the thinking radar from a send until the reply starts, and the reply still streaming; a reply that arrives while you are scrolled up shows the `N new` pill. The composer sends to the shown agent (`Stop & send` while it is mid-turn); its Skills dropdown and the `/` menu pick a skill.
- **Tool pages** (`toolpages`): each tool's own page in a shared frame (status head, the tool's view, a chat strip that asks Main about it, a side form for its settings). A tool tab's words come from the page.
- **Settings** (`settings`): sections in order: Tools (switches and health; the setup wizard in the `setup` view), Skills, Appearance, Models, Named managers, Full auto, Advanced (updates, Away, console health, devices, header usage).
- **Help and the tour** (`shell/help`, `shell/tour`): Help lists what each tab does and the keys; the tour walks Home, the first tool tab and Settings.
- **Questions** (`questions`): a non-modal dialog, in Home's pinned stack or docked bottom right of `main` on other pages.

## 6. Motion

`--ease-out: cubic-bezier(0.2, 0, 0, 1)` for things that appear, `linear` for colour. Nothing animates on initial load or SSE replay. `--ease-out` and `--duration` are theme tokens, so a theme may set its own: Quiet Desk's curve above doesn't bounce, while Sticker Sheet's overshoots a little (a sticker pressed down springs back) and Flight Deck's and Signal Box's step. Reduced motion still applies over every theme.

| Trigger                                           | Animation                                                                                                                                                                                             |
| ------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Message or feed row appended live                 | opacity 0→1, translateY 4px→0, 160ms ease-out                                                                                                                                                         |
| Page switch                                       | incoming opacity 0→1 + translateY 3px→0, 140ms ease-out; outgoing removed instantly                                                                                                                   |
| Tab status text changes                           | new text opacity 0→1, 120ms (span keyed by value)                                                                                                                                                     |
| Help panel, popovers and the question dialog open | opacity 0→1, 120ms ease-out; close instant                                                                                                                                                            |
| Phase dot                                         | listening: static. starting and thinking: opacity 1↔0.35, 1200ms ease-in-out, infinite alternate. speaking: three 2px bars scaleY 0.3↔1, 900ms ease-in-out, infinite alternate, staggered 0/150/300ms |
| Row, tab and button hover                         | background-color and border-color 80ms linear                                                                                                                                                         |
| Sending → sent (chat rows)                        | opacity 0.6→1, 120ms linear                                                                                                                                                                           |
| Thinking radar                                    | sweep rotates 360° every 1.4s, linear, infinite; reduced motion: still at 45°                                                                                                                         |
| `↓ N new` pill                                    | opacity 120ms; click scrolls `smooth` (instant under reduced motion); live auto-follow is instant                                                                                                     |

`prefers-reduced-motion: reduce`: no translates, no infinite animation (the thinking radar stands still, dots stop pulsing; the words carry the state), opacity fades at 80ms.

## 7. Keyboard and focus

`Ctrl+1` Home, `Ctrl+2` to `Ctrl+8` the tool tabs in row order, `Ctrl+9` Settings. Esc closes Help and never changes view. On Home a printable key typed outside a text field goes to the composer. A tab's arrow keys only move focus; Enter or Space opens it. Focus rings use `--focus`; every control can be reached and used by keyboard.

## 8. Rendering Claude's text

`react-markdown` + `remark-gfm`, producing React elements (never `innerHTML`). Raw HTML shows as literal text. `urlTransform` keeps `http:`/`https:` only; other hrefs render as plain text. Links: `<a target="_blank" rel="noopener noreferrer" title={href}>`, accent, underline at 50% alpha, full on hover. Images never fetch: rendered as a link `[image] alt`. Bodies get `overflow-wrap: anywhere`.

| Element              | Look                                                                                |
| -------------------- | ----------------------------------------------------------------------------------- |
| Paragraph            | body text, 12px between blocks (under the 16px between messages)                    |
| h1 / h2 / h3+        | 600 at body +2 / body / body; h2 uppercase, 0.06em tracking; 4px to the block below |
| Bold / italic        | 600 / the text face's italic                                                        |
| Inline code          | `--bg-3`, 0 0.3ch padding, 2px radius                                               |
| Code block           | the `.panel`, 13px on 20px rows, horizontal scroll on a thin bar, no highlighting   |
| Lists                | 2ch indent per level, `-` and `1.` markers in `fg-2`, 3 levels                      |
| Task item            | checkbox as text `[ ]` / `[x]` in `fg-2`                                            |
| Blockquote           | 2px left `--rule`, 1.5ch padding, text `fg-2`                                       |
| Table                | plain cells, 0 1ch padding, 1px `--rule` under the header, scroll wrapper           |
| Rule / strikethrough | 1px `--rule` / line-through in `fg-2`                                               |

## 9. Implementation notes

React 19 with Vite; plain CSS modules over the token contract, no UI library. State is one reducer store (`state`) fed by the session and the event stream; folders import each other only through `index.ts`, and each has a README. The phone page shares `api`, `state`, `status`, `messages`, `settingskit` and the other small packages but never imports `settings`, `shell` or `toolpages`.

## 10. Words

One word per thing, everywhere a person reads it: buttons, the log's action rows, Help, the server's results and errors. Identifiers, API fields, CLI names and file names keep their own names (`orchestrator`, `hub`, `board.load`, `console tasks`); this is only the text people read.

| Thing                                       | Say                                                                                                                                                                        | Not                                                                          |
| ------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------- |
| Main, the Claude agent the console talks to | **Claude** in status words; **Main** for the agent in the tree and chat; "Claude session" when the session itself matters; `No Claude session` when main isn't in the tree | "orchestrator", "Signal session", "the running session", "claimed", "linked" |
| The voice feature and its process           | **Voice** (`Start voice`, `Voice is running`, `started outside the console`)                                                                                               | "voice hub", "the hub", pid, `hub.log`, "started by external"                |
| The board system (on / off)                 | **whiteboard** (`Realign whiteboard`, `The whiteboard is off`)                                                                                                             | "board" for the surface or the system                                        |
| Where things show                           | **projector** (`On the projector now`, `The to-do list is on the projector.`)                                                                                              | "on the board"                                                               |
| One saved picture                           | **saved board**                                                                                                                                                            | "save" as a noun, "refresher"                                                |
| Unsaved items on the projector              | **a drawing**                                                                                                                                                              | "your board"                                                                 |
| Putting something up                        | **Send to projector** (button and log row: `Send to projector: "lecture"`)                                                                                                 | "load board", `board load`                                                   |
| The list                                    | **to-do list**                                                                                                                                                             | "todo list", `board todo`                                                    |
| Task states                                 | **needs you / review / building / queued / done**                                                                                                                          | the status number                                                            |
| Presence                                    | **Here / Away / Asleep**; `I'm away`, `I'm back`                                                                                                                           | "Away/Here switch", "away mode"                                              |
| What a button does                          | **runs right away** (in the console)                                                                                                                                       | "runs at once in the console, without Claude"                                |

## Where the detail lives

- Shell, header, tabs, Home, Help and the tour: ds1.
- Skills: ds2.
- The look directions and themes: `src/styles/README.md`.
