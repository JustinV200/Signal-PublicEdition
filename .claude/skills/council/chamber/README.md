# Council chamber

The animated show for a council (see [../SKILL.md](../SKILL.md)). Cute robot members debate in a congress chamber, the board runs the instant-runoff rounds, and President Fable signs or vetoes. It replays a finished council from its `transcript.json`, or follows a running one live and lets the user speak from the gallery.

## Run it

From the repo root:

```
uv run --no-project python .claude/skills/council/chamber/show.py <council folder>          # static replay
uv run --no-project python .claude/skills/council/chamber/show.py <council folder> --live   # follow a running council
```

- **Static** bakes `<folder>/transcript.json` into one self-contained `<folder>/chamber.html` (no network, no external files) and opens it.
- **Live** serves the page on `127.0.0.1` with a free port and prints the URL. The page polls `GET /transcript.json` (token needed, like the floor) about every 2 s and plays new phases as they land, showing "Deliberating..." in between. The gallery box posts to `POST /floor`, which needs the per-run token baked into the page (403 without it), takes at most 4 KB of JSON `{"text"}`, and appends `{"ts", "text"}` as one line to `<folder>/floor.jsonl`. No other routes. Ctrl+C stops it.
- `--no-open` skips opening the browser.
- The gallery is labelled "Citizen <name>", with the name from `SIGNAL_OWNER_NAME` in the repo-root `.env` (the key the task console uses), or plain "Citizen" when it isn't set. The page sets it as text only.
- To try it: copy `sample-transcript.json` to a scratch folder as `transcript.json` and run `show.py` on that folder.

## Controls

Space play/pause, Left/Right step, N next phase, B back a phase, R restart, `[` `]` speed, T full statements, M members, F fullscreen, L latest (live), Esc closes a card. Click a bot for its philosophy, a board row for the full proposal.

Openings and rebuttals show the member's own headline under the label "Headline (author)", with a "Full statement" toggle that opens the exact text in place (it stays open for later speakers until closed). A statement with no headline shows its first sentence, cut at about 140 characters, labelled "Opening line".

`chamber.html#step=34` opens on step 34. Adding `still` (`#step=34&still`) pauses and turns all motion off, which is what to use for screenshots.

## Colourblind rule

Nothing is told by colour alone. Members are told apart by seat number, hat, a face or neck feature and name tag (body colour is flair). Votes, eliminations, the winner, VETO and SIGNED all carry words, ticks, crosses and numbers.

## Files

| File | What it does |
|---|---|
| `show.py` | CLI entry point: static build or live server. |
| `chamber_page.py` | Builds the page: inlines `css/`, `js/`, `art/` into `chamber.html`, injects the transcript, token and citizen label safely. |
| `chamber_live.py` | The local server: page, transcript, token-checked floor. |
| `owner.py` | The gallery label, "Citizen <name>", from `.env`'s `SIGNAL_OWNER_NAME`. |
| `chamber.html` | Markup shell with the slots `chamber_page.py` fills. |
| `art/` | Drawings: the backdrop, and the cast (bots, hats, features, the President, the citizen). |
| `css/` | `layout` (stage, bars, cards), `panels` (bubble, board), `cast` (floor and bots), `effects` (motion). |
| `js/dom.js`, `js/data.js`, `js/main.js` | DOM helpers (text only via `textContent`), transcript source, floor post and citizen label, start-up wiring. |
| `js/timeline/` | `model` (transcript to beats), `scene` (state at a beat), `play` (timer, speed, jumps). |
| `js/view/` | `bots`, `stage`, `bubble`, `board`, `ruling` (banner, stamp, final card), `overlays` (roster, proposal). |
| `js/controls/` | `controls` (buttons, keys, scaling), `floor` (gallery box). |
| `sample-transcript.json` | A full sample run: 5 members, a gallery remark, a tiebreak, a veto, signed in session 2. |
| `test_show.py` | Tests: script-injection escaping, token and Host checks, no other routes, floor append, the citizen label. |

The page reads the transcript exactly as [../transcript-schema.md](../transcript-schema.md) defines it, including partial ones. A new JS or CSS file must be added to the lists at the top of `chamber_page.py`.

## Tests

```
uv run --no-project --with pytest python -m pytest .claude/skills/council/chamber
```

Depends on the Python standard library only (pytest for the tests).
