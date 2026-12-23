# transcript

Home's read-only view of one subagent's transcript (ds1 4.3a). Opening a subagent row in the tree swaps the sheet's head, log and composer for this; the composer stays mounted (hidden) so a draft survives.

Public API: nothing is exported through an index; `Home.tsx` imports `SubagentSheet` (`SubagentHead`, `GoneHead`, `TranscriptBody`, `ReadOnlyFoot`) and `openSub` (`OpenSub`, `resolveOpenSub`). It depends on `api` (`getTranscript`), `agents` (`StateLabel`, `subagentStateLook`), `scroll` (`useFollow`, `NewPill`), `state`, `time` and `ui`.

## Files

- `SubagentSheet.tsx`: the head, the body (live transcript or the gone sentence) and the read-only foot.
- `TranscriptList.tsx`: `Show earlier`, the live or finished line, the entries, the follow pill and the hidden `N new steps` status.
- `TranscriptEntry.tsx`: one step; every string is a React text child (never HTML or markdown).
- `useTranscript.ts`: reads the newest page, then newer ones while the subagent runs, and older ones on `Show earlier`. Mount it with a `key` of the manager and subagent.
- `transcriptState.ts` (pure page merging and the 1500-entry cap), `poller.ts` (pure polling: one read at a time, one last read after it stops), `useNewStepsStatus.ts`, `openSub.ts`, `transcriptWords.ts` (every sentence), `transcript.module.css`.

## Decisions

- The text is the subagent's own log: untrusted. `api/agents/transcript.ts` strips control and direction-override characters; rendering never uses HTML or links.
- Polling follows the tree's state word (`running`), every 2 s, and does one last read after it stops.
- A failed read keeps what is shown and retries on the next round; `Try again` shows once it has stopped.
