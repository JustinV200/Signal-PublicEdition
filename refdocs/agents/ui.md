# UI

For any agent building or reviewing a screen in Signal. [AGENTS.md](../../AGENTS.md) applies too.

## Screens

- **No clutter:** one main action per screen. Show what's needed now; put the rest behind **Advanced** or a click.
- **Plain words,** not jargon. An error says what happened and what to do next. Use one word per thing (DESIGN.md, Words).
- **Never colour alone,** so that people who can't tell colours apart miss nothing. Pair it with words, numbers or shapes (`ui/Mark`).
- **Design every state:** empty, loading, error, offline, "couldn't check". Never show a guess as a fact: say "not read yet" or "last known".
- **Never lose typed text,** through a refused send or a page switch. Only success empties the box.
- **Buttons don't move under the pointer.** Hold list order while it's in the list, and add new lines where they shift no rows.
- **Keyboard and phone both work:** every control has a keyboard route and visible focus; at 360px nothing scrolls sideways and controls are at least 48px.
- **Long names** wrap, or end in an ellipsis with the full name in a tooltip.

## Approvals

- Say exactly what will happen, including what can't be undone.
- The safe choice is the default. `ConfirmInPlace` focuses **Yes**, so use it only for the user's own row actions (delete, close, stop), never to grant access, permission or trust. For those, focus Cancel or Deny and delay the yes.
- Holding Enter or a fast double click can't confirm.
- The warning stays visible next to the button.
- Other people's text is shown as plain text, marked as theirs, and never looks like Signal's own.

## Reuse

Paths are under `tools/console/web/src/`.

- Controls: `ui/` ([README](../../tools/console/web/src/ui/README.md)): `Button`, `Mark`, `StateTag`, `ConfirmInPlace`, `Switch`, `Select`. Empty state: `empty/`.
- Tokens: `styles/tokens.css`, themes in `styles/themes/` ([README](../../tools/console/web/src/styles/README.md)). No literal colour, font or spacing.

## Checks

- **Per landing:** screenshot the default theme, **Quiet Desk**, with High contrast off and on, at **1280px and 360px**.
- **Once per milestone:** all themes.

## Review

- **Blocking:** anything that could mislead or lose work, a missed requirement or acceptance criterion, or anything [reviewing.md](reviewing.md) calls blocking.
- **Small:** cosmetics that can't mislead, lose work or miss a requirement.
- **Unsure:** blocking.

## Detail

- [Console design spec](../../tools/console/web/DESIGN.md): layout, type, motion, keys, words.
