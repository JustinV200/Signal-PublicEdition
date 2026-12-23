// The words and marks of the mail digest page (ds4 comms spec 3): the last run as a word and a
// shape, the next scheduled run and the tab words. Pure (every function takes its `now`).
import type { MarkShape } from "../../../ui";
import { clockOf, dateKeyOf, parseLocal, weekdayOf, whenShort } from "../shared";
import type { DigestData } from "./parse";

/** The name of the scheduled task (`tools/mail-digest/schedule.psd1`'s `TaskName`). */
export const TASK_NAME = "Signal mail digest";

const MS_PER_DAY = 86_400_000;
const CLOCK_WIDTH = 5;

/** The last run as a mark, a state word and the facts after it. */
export interface RunLook {
  shape: MarkShape;
  word: string;
  facts: string;
}

/** The next `HH:MM` after `now` as `Tue 07:00`; "" when there are no run times. */
export function nextRun(runTimes: readonly string[], now: number): string {
  const times = runTimes.map((time) => time.padStart(CLOCK_WIDTH, "0")).sort();
  for (const days of [0, 1]) {
    const day = dateKeyOf(new Date(now + days * MS_PER_DAY));
    for (const time of times) {
      const at = `${day}T${time}`;
      if (parseLocal(at).getTime() > now) return `${weekdayOf(at)} ${time}`;
    }
  }
  return "";
}

/** The last run's look: running beats failed beats no run yet beats worked. */
export function lastRunLook(view: DigestData, now: number): RunLook {
  const ended = view.endedAt ? whenShort(view.endedAt, now) : "";
  if (view.runningSince) {
    const since = clockOf(view.runningSince);
    return {
      shape: "triangle",
      word: "running",
      facts: `since ${since}${view.isRunningFromPage ? " · started from this page" : ""} · the row updates when the run ends`,
    };
  }
  if (view.failures > 0) {
    const runs = view.failures === 1 ? "1 run" : `${view.failures} runs`;
    return { shape: "cross", word: "failed", facts: `${runs} in a row · last ended ${ended}` };
  }
  if (!view.hasState) {
    const next = nextRun(view.runTimes, now);
    return { shape: "ring", word: "no run yet", facts: next ? `next: ${next} (${TASK_NAME})` : "" };
  }
  const cost = view.costUsd ? ` · $${view.costUsd}` : "";
  return { shape: "check", word: "worked", facts: `ended ${ended}${cost}` };
}

/** The tab's words: a failed run beats a running one beats files to review; "" for nothing. */
export function digestTabWords(view: DigestData): string {
  if (view.failures > 0) return "failed";
  if (view.runningSince) return "running";
  return view.needsReview.length > 0 ? `${view.needsReview.length} to review` : "";
}
