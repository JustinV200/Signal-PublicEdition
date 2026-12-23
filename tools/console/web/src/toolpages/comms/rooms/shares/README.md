# rooms/shares

Agents' files waiting for your yes, at the top of the Files tab. The Code tab links here and answers nothing itself.

- `WaitingShares` (`index.tsx`): the list, Refuse all, and the result lines.
- `ShareRow`: one file, `Look at it` and `Don't share`.
- `ShareLook`: the text (hidden characters spelled out) or a saved copy, then `Share with the room…`, which opens the desktop dialog.

Refusing never asks and is greyed only while another answer is out. Share is off until the text has been on screen for `SETTLE_MS`, or a copy is saved.
