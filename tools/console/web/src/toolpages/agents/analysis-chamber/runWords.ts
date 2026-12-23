// The words and marks of the analysis chamber's runs (ds3 agents spec 3): a status as a
// word and a shape, the five-phase strip, the counts line, the tab words and which
// runs can be cancelled. Pure. A status or phase the chamber adds later reads as its own
// word with the dashed ring, never as a crash.
import type { MarkShape } from "../../../ui";
import { formatClock, formatDayLabel } from "../../../time";
import type { Run } from "./parse";

/** The phases in the order a run moves through them once. */
export const PHASES = ["plan", "collect", "analyse", "critique", "report"] as const;

/** A status as the word and the mark that carry it. */
export interface RunLook {
  word: string;
  mark: MarkShape;
}

const RUN_LOOKS: Record<string, RunLook> = {
  awaiting_approval: { word: "awaiting approval", mark: "diamond" },
  queued: { word: "queued", mark: "ring" },
  running: { word: "running", mark: "triangle" },
  done: { word: "done", mark: "check" },
  failed: { word: "failed", mark: "cross" },
  cancelled: { word: "cancelled", mark: "square" },
};

/** The counts line's order: what needs the owner first, then what is moving, then what ended. */
const COUNT_ORDER = ["awaiting_approval", "running", "queued", "done", "failed", "cancelled"];

/** The statuses a run can still be cancelled in. */
const CANCELLABLE = new Set(["awaiting_approval", "queued", "running"]);

/** A run's status word and mark. */
export function runLook(status: string): RunLook {
  return RUN_LOOKS[status] ?? { word: status || "unknown", mark: "dashedRing" };
}

/** One phase in the strip. */
export interface PhaseMark {
  phase: string;
  mark: MarkShape;
  /** The run's current phase (drawn in 600). */
  isCurrent: boolean;
}

/** The mark of the current phase, by the run's status. */
function currentMark(status: string): MarkShape {
  if (status === "awaiting_approval") return "diamond";
  if (status === "failed") return "cross";
  if (status === "cancelled") return "square";
  if (status === "running") return "triangle";
  return "ring";
}

/**
 * The strip: phases before the current one are done (a run moves through them once), the
 * current one carries the status's mark, the rest wait. A done run has every phase done.
 */
export function phaseStrip(run: Pick<Run, "phase" | "status">): PhaseMark[] {
  const current = PHASES.indexOf(run.phase as (typeof PHASES)[number]);
  return PHASES.map((phase, index) => {
    if (run.status === "done" || index < current) {
      return { phase, mark: "check", isCurrent: false };
    }
    if (index === current) return { phase, mark: currentMark(run.status), isCurrent: true };
    return { phase, mark: "ring", isCurrent: false };
  });
}

/** `1 awaiting approval · 2 running · 4 done`: zero counts dropped. */
export function countsLine(runs: readonly Pick<Run, "status">[]): string {
  const counts = new Map<string, number>();
  for (const run of runs) counts.set(run.status, (counts.get(run.status) ?? 0) + 1);
  const known = COUNT_ORDER.filter((status) => counts.has(status));
  const others = [...counts.keys()].filter((status) => !COUNT_ORDER.includes(status));
  return [...known, ...others]
    .map((status) => `${counts.get(status)} ${runLook(status).word}`)
    .join(" · ");
}

/** Whether a run in `status` can be cancelled. */
export function canCancel(status: string): boolean {
  return CANCELLABLE.has(status);
}

/** The tab's words: `1 awaiting approval`, else `2 running`, else "". */
export function chamberTabWords(runs: readonly Pick<Run, "status">[]): string {
  const awaiting = runs.filter((run) => run.status === "awaiting_approval").length;
  if (awaiting > 0) return `${awaiting} awaiting approval`;
  const running = runs.filter((run) => run.status === "running").length;
  return running > 0 ? `${running} running` : "";
}

/** What Details' Publish says (ds3 agents spec 3), from the run's state and its status read. */
export function publishWords(run: {
  isPersonal: boolean;
  status: string;
  isPublishable: boolean;
}): string {
  if (run.isPersonal) return "kept personal, never published";
  if (run.isPublishable) return "Main can publish it: ask Main";
  if (run.status === "failed") return "nothing to publish: the run failed";
  if (run.status === "cancelled") return "nothing to publish: the run was cancelled";
  if (run.status === "done") return "not offered for publishing";
  return "not yet (the report isn't done)";
}

/** Details' Created: the day and the time, `today 14:02`, `Mon 13 Oct 09:10`. */
export function createdWords(at: string, now: number): string {
  return `${formatDayLabel(at, now)} ${formatClock(at)}`;
}
