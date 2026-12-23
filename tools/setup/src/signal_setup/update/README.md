# update

`setup update [--check] [--yes]` (Linux): one command that brings this checkout and everything running from it up to date.

0. When an earlier update was killed while Signal was off (`.setup/update-stopped.json` is still there), starts what it had stopped. This comes first, also with `--check`, but never once Signal has moved to another PC. Only a start that worked removes that file.
1. Fetches, and says the branch (when it isn't main), what is new, which agents are working, what the trading desk and a job application have open, and what restarts. `--check` ends here.
2. Asks. `--yes` skips the question. With nothing new and nothing left over from an earlier update it ends without asking.
3. Takes the main checkout's lock (the one landing and the life sync use), so a second update is refused. One whose process is gone is taken over. Works out the new version while Signal still runs: local commits (the life sync's) go on top of the new ones in a worktree of its own (`.setup/update-worktree`, removed afterwards). If they clash or include a merge (a rebase would drop what only the merge holds), or the new version changes a file with uncommitted work in it, the update names them and ends. The same goes for a lock file a killed git left (`index.lock`, or a branch's). Nothing was changed and Signal wasn't stopped.
4. Saves the list of what runs, then stops all of it by name and waits until nothing is still shutting down (a service may save files while it does), so no old program runs on new files and nothing commits meanwhile. If something doesn't stop in time, nothing is changed. Then one `git checkout` moves the checkout to the new version. Uncommitted edits, staged or not, stay where they are: they are never stashed or moved, and git refuses before writing anything if one is in the way. A commit made in the very moment git starts undoes the switch. It runs in a session of its own, so Ctrl+C and a closing terminal never reach git mid-way; a stop signal waits for it and is acted on after.
5. `setup sync` for each venv whose dependencies changed, and the console page's build when `tools/console/web` changed. "Changed" counts from the commit last fully done (`.setup/update.json`, the commit the pull reached, written once everything finished), so a second run after a failure finishes the job; a missing or unusable value does everything.
6. Starts exactly what ran before (output is never allowed to stand in its way, so a closed terminal can't skip it), also when a step failed or a stop signal came (a failed `daemon-reload` doesn't skip the start), and says what didn't come back, including a unit that keeps crashing. A service the owner had stopped by hand stays off.

Every way it ends says what is true of the files: nothing was changed, some may already be new, or the new version is in but the update isn't finished.

Known limit: a `kill -9` or power cut in the moment git writes files can leave some of them already new, and a lock file of git's behind. No edit is lost. The next run says so, and once that lock file is removed, a run takes files that are already new as done (staged or not) and finishes. It names one that was cut off half written, with the command that puts it right (`git checkout -- <file>`, or `rm` for a new one; both work from any folder). A file you save by hand in the very moment git writes that same file can be lost.

It refuses to run from inside one of Signal's services (an agent's shell, say), since step 4 would end it. The public edition has `console update` instead.

- `command.py`: `run_update(root, is_check, is_yes)` and the steps in order.
- `pull.py`: `prepare` and `switch`, steps 3 and 4. `signals.py`: stop signals as an error. `lock.py`: the checkout lock. `record.py`: the last fully done commit. `services.py`: what runs, the stop and the start. `health.py`: the report after the restart. `deps.py`: the outside world.
- `plan.py`: pure: what an update needs from the changed paths, and the words shown before the question.

Depends on `autostart` (which units run) and `sync`.
