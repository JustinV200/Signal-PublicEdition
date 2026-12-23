# transcript.json schema

The council session writes `life/councils/<YYYY-MM-DD>-<slug>/transcript.json` in this exact shape. The chamber animation (`chamber/show.py`) reads it, so don't rename or nest fields. While a council runs, the file is rewritten after every phase: fields not reached yet are simply absent, and `final` is absent until the end.

```json
{
  "version": 1,
  "question": "string",
  "created": "ISO-8601 timestamp",
  "president": {"name": "President Fable", "model": "fable"},
  "members": [{"id": "m1", "name": "Sen. ...", "philosophy": "string", "seat_role": "string"}],
  "sessions": [{
    "n": 1,
    "remarks":   [{"before": "openings", "text": "string"}],
    "openings":  [{"member": "m1", "headline": "string", "text": "string"}],
    "rebuttals": [{"member": "m1", "targets": ["m2"], "headline": "string", "text": "string"}],
    "proposals": [{"id": "p1", "author": "m1", "title": "string", "text": "string"}],
    "votes":     [{"member": "m1", "ranking": ["p2", "p1"], "reason": "string"}],
    "runoff":    [{"round": 1, "counts": {"p1": 2, "p2": 3}, "eliminated": null}],
    "resolution": {"proposal": "p2"},
    "president": {"decision": "sign", "reason": "string"}
  }],
  "final": {"outcome": "signed", "proposal": "p2", "text": "string", "reason": "string"}
}
```

## Fields

- `version`: always `1`.
- `question`: the owner's question, as asked.
- `created`: when the council started, ISO-8601 with offset.
- `president`: fixed, `{"name": "President Fable", "model": "fable"}`.
- `members[]`: the congress the President picked, 3, 5 or 7 entries (always odd).
  - `id`: `m1`..`mn`.
  - `name`: punny senator-style display name that evokes the philosophy.
  - `philosophy`: the lens this member argues from.
  - `seat_role`: one line, what this seat is here to catch.
- `sessions[]`: one per congress session, at most 3 (a veto starts the next).
  - `n`: session number from 1.
  - `remarks[]`: the owner's words from the gallery, in arrival order. The owner doesn't vote. Always present: starts as `[]` when the session starts, even if they never speak.
    - `before`: the phase the remark came before: `"openings"`, `"rebuttals"`, `"votes"` or `"president"`.
    - `text`: what they said.
  - `openings[]`: opening positions; in session 2+ these are the revised positions after the veto.
    - `member`: member id. `text`: the statement, the canonical record.
    - `headline` (optional): the member's own headline for the statement, 15 words or fewer, written in the same reply. Display-only: the chamber shows it above the full text. Absent when the member gave none; the chamber then shows the statement's first sentence instead.
  - `rebuttals[]`:
    - `member`: member id. `targets`: ids of the members it answers (members only). `text`: the rebuttal.
    - `headline` (optional): as for openings.
  - `proposals[]`: one per member.
    - `id`: `p1`, `p2`, ... unique across the whole transcript (later sessions keep counting).
    - `author`: member id. `title`: short title. `text`: the resolution.
  - `votes[]`:
    - `member`: member id. `ranking`: every proposal id of the session, best first. `reason`: one line.
  - `runoff[]`: every instant-runoff round, in order.
    - `round`: round number from 1.
    - `counts`: first-choice count for each proposal still in, keyed by proposal id.
    - `eliminated`: the proposal id dropped this round, or `null` on the final round (a winner had more than 50%).
    - `tiebreak` (optional): present only when the President broke an elimination tie that first choices and Borda points couldn't, as `{"by": "president", "reason": "string"}`.
  - `resolution.proposal`: the winning proposal id.
  - `president`: the President's call on that resolution.
    - `decision`: `"sign"` or `"veto"`.
    - `reason`: the President's reasoning.
- `final`: the outcome of the whole council.
  - `outcome`: `"signed"` or `"executive_ruling"` (the third session was vetoed too).
  - `proposal`: the signed proposal id, or `null` for an executive ruling.
  - `text`: the signed resolution's text, or the executive ruling's text.
  - `reason`: the President's reason for signing, or for the final veto and ruling.
