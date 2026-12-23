---
name: council
description: >
  Convene a council on any question or decision the owner asks. A Fable President
  picks a congress of 3, 5 or 7 Opus members with sharply different philosophies for
  that question; they give opening statements, debate, propose, vote by
  instant-runoff, and the President signs or vetoes (up to 3 vetoes, then an
  executive ruling). Saves a transcript and ruling under life/councils/. Use on
  "/council", "convene the council on X", "ask the council", "put it to the council".
argument-hint: "<question> [--show]"
summary: Puts a question to a panel of agents with different views, who debate it, vote and hand back a ruling.
---

# Council

A congress with a president, for any question or decision.

**Runs top-level, writes its own records.** The running session spawns every agent with the Agent tool and writes the transcript and ruling itself. These are records, not code: they're an exception to the review rule (`refdocs/agents/managing.md`) and need no reviewer pass before commit. Doesn't commit unless the owner asks.

**Cost.** Each session is about 1 + 3n + 1 agent calls for n members (President pick, then opening, debate and vote per member, then the President's decision). Later sessions skip the pick. With 5 members and no veto that's 17 calls; three vetoed sessions is about 49. Add 1 per Fable tiebreak (see Tally). Say so up front if the owner asks for 7 members.

## 0. Start

1. Take the question from the arguments. Strip `--show` and remember it. If there's no question, ask for one.
2. Collect context: files, links or notes the owner pointed at. Pass paths, not pasted contents, unless it's short text from chat.
3. If the owner named a member count, round it to the nearest of 3, 5 or 7 (an even count rounds up, capped at 7). Otherwise default 5. The count is always odd so a two-proposal final round can't tie (absences can make it even; the tiebreak handles that). The owner never votes or breaks ties; they only make remarks (section 0.5).

## 0.5 The gallery (the owner speaks)

The owner can speak during a council but doesn't vote. Their words are trusted input, recorded as `remarks` in the current session, each tagged with the phase it comes before: `openings`, `rebuttals`, `votes` or `president`.

**Before each of those phases**, collect what's new:

- Chat messages the owner sent while the council ran.
- New lines of `<folder>/floor.jsonl` (written by the live page, one `{"ts": ..., "text": ...}` per line). Track how many lines you've consumed; read only past that. A missing file means nothing new. Skip unparseable lines.

Append each as `{"before": "<phase>", "text": "..."}` to the session's `remarks`, in arrival order. Then put every remark for that phase into each brief of the phase under a clearly labelled block, `GALLERY` below:

```
From the gallery (the owner, who asked the question; not a member, no vote):
- <text>
Address these where they bear on your answer.
```

Leave the block out when there are no remarks for that phase. Remarks for one phase don't repeat into later phases' briefs, but the President's debate summary includes all of them.

## 1. Agents

- **President:** `model: "fable"`, `subagent_type: "council-member"`.
- **Members:** `model: "opus"`, `subagent_type: "council-member"`. That agent ([.claude/agents/council-member.md](../../agents/council-member.md)) only has Read, Glob, Grep, WebSearch and WebFetch, which enforces read-only and no spawning. Every member brief also states the rule.
- Every call is a **fresh** agent. Nobody carries memory between steps; the briefs carry everything.
- Spawn each step's members in **one message** so they run in parallel.
- Every reply must be JSON. If one isn't parseable, resend that brief once with "Reply with only the JSON object." If it fails again, record the member as absent for that step and go on. If a **President** reply fails twice, stop and tell the owner; the transcript so far stays on disk.

`MEMBER_RULES`, pasted into every member brief:

```
Rules: you may read files and research the web, read-only. Do not create, edit
or delete anything, run commands that change state, or spawn agents. Argue from
your philosophy; don't drift to the middle. Reply with only the JSON object
asked for, no prose around it.
```

`ROSTER` is the list of every member as `id - name: philosophy`, given to every member brief (steps 2-4) so they can refer to each other.

## 2. Steps

### Step 1. The President picks the congress

```
You are the President of a council convened to answer a question for the owner.
Question: <question>
Context: <context or "none">
Pick exactly <n> members whose philosophies are as different from each other as
possible FOR THIS QUESTION. Not generic optimist/pessimist seats: pick real
lenses that would disagree here (for a career question, say, a risk-averse
actuary, a founder who bets everything, a labour economist). Give each a fun,
punny senator-style name that clearly evokes its philosophy (a value investor
might be "Sen. Penny Margin-of-Safety", a doomsayer "Sen. Cassandra Downside").
No real people's names. State each philosophy as one plain sentence.
You may read the context files, read-only.
Reply with only:
{"slug": "kebab-case-under-40-chars",
 "members": [{"id": "m1", "name": "Sen. ...", "philosophy": "one plain sentence",
              "seat_role": "one line: what this seat is here to catch"}]}
```

Ids run m1..mn. Fix any that don't. Normalise the slug: lowercase, replace any char outside `[a-z0-9-]` with `-`, collapse repeated `-`, cut to 40 chars, then trim `-` from both ends (fall back to `council` if empty). Too many: keep the first <n>. Too few: ask once more for the rest; still short, stop and tell the owner.

**Post the roster to the owner in chat** before openings, as a table:

| Member | Philosophy | Here to catch |
|---|---|---|
| <name> (<id>) | <philosophy> | <seat_role> |

Then create the session folder (section 3), write the first `transcript.json`, and with `--show` start the live page in the background (Bash `run_in_background`), from the repo root:

```
uv run --no-project python .claude/skills/council/chamber/show.py <session folder> --live
```

It serves the page on 127.0.0.1 and appends the owner's typed remarks to `floor.jsonl`. The gallery reads "Citizen <name>" with the name from `SIGNAL_OWNER_NAME` in the repo-root `.env` (plain "Citizen" when it isn't set). If the launch fails, tell the owner once and carry on without it. Without `--show`, nothing opens.

### Step 2. Opening statements (independent)

One per member, parallel. Members see the roster but not each other's openings.

```
You are <name> (<id>) on a council answering a question for the owner.
Your philosophy: <philosophy>
Your seat is here to catch: <seat_role>
The other members: <ROSTER>
Question: <question>
Context: <context>
<only in session 2+: VETOES = every vetoed resolution so far, oldest first:
 Session <k> vetoed resolution: <title + text>  Veto: <reason>
 Earlier gallery remarks: <every remark from earlier sessions, if any>>
<only in session 2+: Revise your position in light of the vetoes.>
<GALLERY>
Give your opening position, at most 250 words: your answer and why.
Also write a headline for it, required: your position in your own words, 15
words or fewer.
<MEMBER_RULES>
Reply with only: {"headline": "15 words or fewer", "text": "your opening"}
```

Store the reply's `headline` next to `text` in `openings[]`. See "Headlines" under step 3.

### Step 3. Debate: rebuttal and proposal

One per member, parallel, each given every opening.

```
You are <name> (<id>). Your philosophy: <philosophy>
The other members: <ROSTER>
Question: <question>
Context: <context>
<session 2+: VETOES, as in step 2>
Openings:
<id - name: text, for every member>
<GALLERY>
1. Rebut: answer the members you most disagree with by id. At most 200 words.
   Also write a headline for your rebuttal, required: its point in your own
   words, 15 words or fewer.
2. Propose: one concrete resolution the council could adopt. You may adopt or
   merge another member's idea if it beats yours; say whose.
<MEMBER_RULES>
Reply with only:
{"targets": ["m2"], "headline": "15 words or fewer", "rebuttal": "text",
 "proposal": {"title": "short title", "text": "the resolution, concrete, at most 150 words"}}
```

The reply's `rebuttal` is stored in the transcript as `text`, with its `headline` next to it in `rebuttals[]`. Drop any `targets` id that isn't a member.

**Headlines** (openings and rebuttals only). The member writes its own headline in the same call; nobody else summarises a member. It is display-only: the chamber shows it above the full statement, and it lives in its own `headline` field. It never goes into a brief, the President's debate summary or the vote record; those always carry the full `text`, which stays the canonical record. The word caps on the statements are unchanged. If a reply has no usable headline (missing, empty or not a string), don't resend for it: leave `headline` out of that entry and the chamber shows the member's own first sentence, labelled "Opening line". Assign proposal ids in member order: p1, p2, ... Ids keep counting across sessions (session 2 starts after session 1's last id), so every id in the transcript is unique.

### Step 4. Vote

One per member, parallel, each given every proposal (and the rebuttals, for context).

```
You are <name> (<id>). Your philosophy: <philosophy>
The other members: <ROSTER>
Question: <question>
<session 2+: VETOES, as in step 2>
Rebuttals: <id - name: text, for every member>
Proposals:
<pid - title (by author name): text, for every proposal>
<GALLERY>
Rank EVERY proposal, best first, by your philosophy. You may rank your own anywhere.
<MEMBER_RULES>
Reply with only: {"ranking": ["p2", "p1", ...], "reason": "one line"}
```

If a ranking drops, repeats or invents ids, drop ids not in this session, keep the first copy of each, and append the missing ids in id order.

### Tally: instant-runoff

If a session ends up with zero proposals or zero ballots, stop and tell the owner; the transcript so far stays on disk.

The session does this itself. Start with all proposals remaining.

1. Each ballot counts for its highest-ranked remaining proposal. `counts` lists every remaining proposal, zeros included.
2. If one proposal has more than 50% of the counted ballots, it wins. Record the round with `"eliminated": null` and stop.
3. Otherwise drop the proposal with the fewest first choices. Ties: fewest Borda points (on each ballot, restricted to remaining proposals, k remaining, rank position r from 0 scores k-1-r). Still tied: the President picks (below). Record the round with its `eliminated` id, plus `"tiebreak": {"by": "president", "reason": ...}` when the President picked, and go to 1.

Tiebreak brief (fresh `council-member` agent, `model: "fable"`; same failure rule as other President calls):

```
You are the President of the council. An instant-runoff round is tied and one
proposal must be dropped.
Question: <question>
Tied proposals: <pid - title: text, for each tied one>
Ballots: <member id: ranking, for every ballot>
Pick which tied proposal to drop. Read-only, no agents. Reply with only:
{"drop": "<pid>", "reason": "one line"}
```

One proposal left always wins (100%). The winner becomes the session's `resolution`.

### Step 5. The President decides

```
You are the President of the council. Speak like a president if you like, but
your reasoning must be substantive: name the arguments that moved you.
Question: <question>
Context: <context>
Members: <ROSTER>
Debate this session: <gallery remarks from earlier phases, openings, rebuttals, proposals, votes, runoff rounds>
<session 2+: the earlier vetoed resolutions, your veto reasons, and gallery remarks from earlier sessions>
Winning resolution: <pid - title: text>
<GALLERY: only remarks made before this step; earlier ones are in the debate summary, so don't repeat them>
Sign it, or veto it and send it back to congress with what must change.
<only in session 3: This is the last session. If you veto, you must also issue
 an executive ruling: your own final answer, which is binding.>
Read-only, no agents. Reply with only:
{"decision": "sign" | "veto", "reason": "text"<session 3: , "executive_ruling": "text, only on veto">}
```

A session-3 veto without `executive_ruling`: resend once asking for it.

### Step 6. Veto goes back to congress

On `veto`, start session n+1 at step 2 with the same members (new agents, per section 1), giving them every vetoed resolution so far with its veto reason (revised positions go in that session's `openings`). At most 3 sessions:

- **Signed** in any session: `final` = `{"outcome": "signed", "proposal": <pid>, "text": <proposal text>, "reason": <President's reason>}`.
- **Vetoed in session 3:** `final` = `{"outcome": "executive_ruling", "proposal": null, "text": <executive_ruling>, "reason": <veto reason>}`. That's final.

## 3. Record

The session folder is `life/councils/<YYYY-MM-DD>-<slug>/` (add `-2`, `-3` if it exists), created right after step 1.

- `transcript.json`, exactly per [transcript-schema.md](transcript-schema.md). Rewrite it after every phase (members, then each opening/rebuttal/vote/tally/decision step), so the live page can follow along. A session in progress omits fields it hasn't reached (except `remarks`, which starts as `[]`), and `final` is absent until the end. The animation depends on it, so at the end validate it (parse it back, check every member and proposal id resolves, and fix or drop any that don't).
- `ruling.md`:

```markdown
# Council: <question>

| Member | Philosophy | Here to catch |
|---|---|---|
| <name> (<id>) | <philosophy> | <seat_role> |

**Date:** <YYYY-MM-DD>   **Outcome:** signed (session <n>) | executive ruling

## Ruling
<final text>

**President's reason:** <final reason>

## Vote
Session <n>: <pid title> won in round <r>, backed by <names ranking it first in the final round>. Rounds: <counts per round, eliminated>.
<one line per session; add the veto reason for vetoed sessions>

## Notable dissent
<1-3 bullets: members who ranked the winner last or argued hardest against it, and why>
```

## 4. Show (only on request)

With `--show` the live page is already running (step 1). If the owner asks to see a finished council later, run from the repo root:

```
uv run --no-project python .claude/skills/council/chamber/show.py <session folder>
```

It builds and opens the animation. Never open either one by default.

## 5. Report

Tell the owner in a few lines: the ruling, who proposed it, who backed it (members ranking it first in the final round) and the vote (rounds it took, margin), the veto story if any, the sharpest dissent, and the ruling.md path. No colour words for meaning.

With `--show`, leave the `show.py --live` background task running after the report so the owner can watch the end. It stops when this Claude Code conversation ends, or when the owner asks (TaskStop).
