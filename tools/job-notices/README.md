# job-notices

Emails the owner about the job hunt. jobhunt calls it before and after every run; it also runs by hand:

```
uv run --project tools/job-notices --frozen job-notices --dry-run   # print the tracker emails that are due, send nothing
uv run --project tools/job-notices --frozen job-notices             # one real pass
```

## What it sends
| Email | When | Made by |
|---|---|---|
| `Apply yourself: ...` | a run logged a preferred job paying `High pay from` or more that it couldn't complete (missing answer, CAPTCHA, maybe-list, failed submit) | code |
| `Job rundown: ...` | every `Rundown email every N days`, through yesterday: what was applied to, and what's waiting on you | code |
| `Weekly job total: ...` | the first pass after Sunday 20:00: the week's applications (Monday to Sunday) and the total so far | code |
| `Interview: ...`, `Assessment: ...`, `Offer: ...` and so on | an employer replied: what they want, the deadline, how to prep, what to cover, questions to ask | Claude, no tools |

Settings are lines in `life/areas/job-search/runbook.md` (`setup config jobhunt`): `High pay from`, `Rundown email every N days` (0: off), `Weekly total email` and `Employer reply emails`. The last three are off until their line is in your runbook, so a runbook made before December 27, 2026 sends none of them. Preferred kinds and pay come from the `[pref: ...]` and `[pay: ...]` tags runs put in the notes of `applications.csv`, so rows from before the tags are in the rundown but can't be standouts.

Mail is checked when a run starts and ends, not live. The first pass looks back 14 days. Receipts, verification codes and job alerts are ignored. Prep notes are also saved in `life/areas/job-search/replies/`.

## Turning it on after an update
Setup makes `life/areas/job-search/runbook.md` once and never changes it, so an update leaves yours as it was: runs work as before and none of these emails go out. To get preferred jobs, the maybe-list, retries and the emails, swap in the new runbook. From the repo folder, in PowerShell (Linux: the same with `cp` and `./setup.sh`):

```
Copy-Item life\areas\job-search\runbook.md life\areas\job-search\runbook.old.md
Copy-Item tools\jobhunt\templates\runbook.example.md life\areas\job-search\runbook.md
.\setup.cmd config jobhunt
uv run --project tools/job-notices --frozen job-notices --dry-run
```

`config` asks for your settings again; the old ones are in `runbook.old.md`, as are any rules you added by hand (copy those across). The dry run prints what would be emailed and sends nothing. To go back, copy `runbook.old.md` over `runbook.md`.

## Needs
- The mail tool, with the account whose address is both profile.md's `Email to apply with` and the mail tool's `SELF_ADDRESS`. `uv run --project tools/mail mail accounts` should say `ok`; if it says `needs re-auth`, run `uv run --project tools/mail mail add personal`.
- Claude Code signed in (reply emails only).

## Security
- Every email goes through `mail send-self`, which can reach only the owner's own address.
- Employers' emails are untrusted. The two Claude calls that read them get no tools, no MCP servers and an empty folder; the answer is thrown away if the init event shows anything else. Links in what Claude writes are removed: open the original email instead.
- What was sent is saved in `.state/sent.json` after each email. A failure is retried on the next pass, printed to jobhunt's log, and put in the brief (`job-notices:problem`), since email may be what broke.

## Layout
`cli.py` (one pass), `reports.py` (the tracker emails), `replies.py` (employer replies), `model.py` (the locked-down Claude call), `mail.py` (the mail CLI), `tracker.py`, `settings.py`, `state.py`, `text.py`, `paths.py`, and `prompts/`. Depends on `packages/brief`, and on tools/mail's command line.

Tests: `uv run pytest` (fake inbox, model and outbox; no network).
