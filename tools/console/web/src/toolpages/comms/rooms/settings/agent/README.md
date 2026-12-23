# settings/agent

The model and who runs asks: `AgentSection` (`index.tsx`). `I run asks for this room` is `../access`.

- `ModelPick.tsx`: the model, never back to the default (the daemon takes only text).
- `PayerChoice.tsx`, `PayerRadios.tsx` and `payerPickers.tsx`: who runs asks; the write sends `was`.
- `payer.ts`: the radios to and from `Payer`, and what choosing yourself also does (daemon `agent/rules/payer.py` `consents`).

Depends on `api/rooms`, `rooms`, `models`, `state`, `ui`, `members` (`AlsoNotes`), `../form` and `../room/useSave`.
