# agents/model

The tree's model button and panel (spec sections 2 to 4). Home shows them; the phone page only shows the label, the reason and the switch line.

- `ModelButton`: the `Sonnet ▾` button, the row's other buttons, then the panel.
- `ModelPanel`: why this model, usage, and the switch; a move to another source is asked about first. `PanelView` draws it; `OptionGroup` is one source's rows.
- `SwitchLine`: the daemon's line while an agent moves to another source, and after a move that didn't work. The button and the head's Clear and Restart are off while it runs.
- `SubagentPanel`: asks the parent to move a running subagent (`SubagentForm`).
- `PanelFrame`: the shared box: focus on open, Escape, arrows, Home and End (`rowKeys.ts`).
- `modelWords.ts`: the words and the two list rules. `useModelOptions.ts`: reads the menu.

The rules (cap, sources, busy) are the daemon's: the page draws the `refused` text it gets.

Public API: `index.ts` (`ModelButton`, `ModelPanel`, `SubagentPanel`, `SwitchLine`, `modelText`, `agentWords`, `isSwitching`, `SWITCHING_WORDS`). Depends on `api`, `state` and `ui`.
