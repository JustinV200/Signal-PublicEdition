# life/ (optional)

This is a private folder for your own notes, like your responsibilities, weekly plans and an inbox, that agents read so they have some context. Everything in it except this README is gitignored, so git never picks it up. You don't need it to use Signal.

The tools that use it, if you set them up:

- `tools/mail-digest` adds dated lines from email to `inbox.md`, the current week's plan and the READMEs for your areas or courses, and starts each new week (see [Weeks](#weeks)). Lines that came from email end in `(mail)`.
- `tools/whiteboard` shows the week plan's open `- [ ]` todos on its to-do view and can tick them off.
- `tools/jobhunt` keeps its runbook, profile, resume and tracker in `areas/job-search/`.
- `tools/analysis-chamber` puts runs that don't touch personal data in `analyses/`.
- The `council` skill saves each council's `transcript.json` and `ruling.md` in `councils/<YYYY-MM-DD>-<slug>/`.
- The browser tool may upload files from here, and the mail tool may attach them to drafts (each tool's `[uploads] roots`).

To start, just make an empty `inbox.md` here.

## Weeks

A term is whatever stretch of time you plan in. It could be a semester, a quarter or a whole year.

- Each term has `terms/<term>/README.md`, then one folder per week, `terms/<term>/weeks/<Monday YYYY-MM-DD>-to-<Sunday MM-DD>/`, holding `plan.md`, `log.md`, `review.md` and a `workspace/` for that week's scratch files.
- Todos look like `- [ ] [tag] task (due YYYY-MM-DD HH:MM)` with a 24-hour clock, or `(due YYYY-MM-DD)` when you don't know the time. Late items go in `## Overdue` at the top of the plan.
- A term's README can say `Term dates: YYYY-MM-DD to YYYY-MM-DD` on a line of its own. Once that term has ended and no other term folder's dates cover the week, the rollover stops until you add the next term's folder with its own `Term dates:` line. It tells you once a week while it's stopped. A term without the line never ends.
- The rollover happens on its own. Each mail digest run starts the current week if it isn't started yet, and so does each assignment check. With an `inbox.md` and no weeks yet, it starts the first one, in the term whose dates cover it, else your only term folder, else a new `terms/<year>/`.
- A new week is made from `templates/week-plan.md`, `week-log.md` and `week-review.md`, or built-in defaults if you have none. Last week's open todos move over marked `carried from <MM-DD>`, past-due ones go to `## Overdue` and last week's `review.md` counts get filled in. It never ticks or drops anything, and it catches up if you missed some weeks.
- To run it yourself use `uv run --project tools/mail-digest --frozen --no-sync mail-digest rollover`, with `--dry-run` to preview.
- Try not to make next week's `plan.md` by hand, let the rollover start it. If one is made early anyway, the rollover merges the carried todos into it once.
