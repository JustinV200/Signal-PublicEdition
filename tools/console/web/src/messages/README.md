# messages

The chat message pieces Home's log and the phone's Chat share: `DateDivider` (a day label between rows), `MessageFrame` (the Quiet Desk frame: who in the display face (You, the agent's name, Note, Action) and the time above the body, your messages a right-hand `--accent-soft` bubble) and `MessageRow` (one row in its frame; a reply cut off mid-stream ends with `(interrupted)`; an action row ends with where its run has got to: sending, working, done with what happened, and a failed one adds the error and a Retry button). Messages sit two `--sp-4` apart, further than a reply's paragraphs (`markdown`), and back-to-back action rows closer, as one group. Only a chat row fades while sending; an action row's `sending...` says it.

Public API: `index.ts` (`DateDivider`, `MessageFrame`, `MessageRow`). Depends on `state`, `time`, `markdown` and `ui`.
