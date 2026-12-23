// What a room skill's row and review say about approval, in the page's own words. Pure.
import type { RoomSkill } from "../../../../../api/rooms";
import type { MarkShape } from "../../../../../ui";
import type { Known } from "../form";

export interface SkillState {
  shape: MarkShape;
  words: string;
  /** An approval may lie under it. */
  canTakeBack: boolean;
}

const STATES: Record<RoomSkill["state"], SkillState> = {
  approved: { shape: "check", words: "Approved", canTakeBack: true },
  auto_approved: { shape: "check", words: "Approved automatically", canTakeBack: true },
  changed: { shape: "half", words: "Changed since you approved", canTakeBack: true },
  not_approved: { shape: "ring", words: "Not approved", canTakeBack: false },
};

/** A refused skill is never shown as approved, whatever its state says (contract 4.4). */
export function skillState(row: Pick<RoomSkill, "state" | "problem">): SkillState {
  if (row.problem !== null) return { shape: "cross", words: "Not usable", canTakeBack: true };
  return STATES[row.state];
}

/** Whether `Approved: <name>` is still true of a fresh list. */
export function isStillApproved(rows: readonly RoomSkill[], name: string): boolean {
  const row = rows.find((each) => each.name === name);
  return row?.state === "approved" && row.problem === null;
}

/** What taking an approval back did; it still runs while automatic approval may be on. */
export function takenBackWords(isAutoMaybeOn: boolean): string {
  return isAutoMaybeOn
    ? "Approval taken back, but this room's skills are approved automatically, so it still runs."
    : "Approval taken back";
}

/** The `Runs with` line of a review. */
export function runsWithWords(fullAuto: Known<boolean>): string {
  if (fullAuto.kind !== "known") return "? couldn't check whether room full auto is on";
  return fullAuto.value
    ? "every tool, without asking you: room full auto is on"
    : "the tools you allowed in this room";
}
