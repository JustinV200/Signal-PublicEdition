// Skills as menu rows, each off with the reason it can't run. Room skill names and descriptions
// are members' text. Pure.
import type { CommandRow } from "../../../../../api";
import type { RoomSkill } from "../../../../../api/rooms";
import { visiblePath } from "../../../../../ui";

/** The box's own command names: a skill named like one can't be told apart from it. */
const RESERVED = new Set(["compact", "clear", "model", "stop", "context", "cost", "help"]);
const TAKEN = "Same name as a room command";
const UNTYPEABLE = "Its name can't be typed as /name";

/** Room skills waiting on the reader's approval: the row's reason, and what the list offers. */
export const REVIEW_WORDS = new Map([
  ["Changed since you approved it", "Changed since you approved: review"],
  ["Not approved by you yet", "Not approved: review"],
]);
const [CHANGED, NOT_APPROVED] = REVIEW_WORDS.keys();

function roomReason(skill: RoomSkill, shown: string): string {
  // A space or slash would make the typed `/name` mean another skill.
  if (shown !== skill.name || /[\s/]/.test(skill.name)) return UNTYPEABLE;
  // A problem wins over the state (Amendment 18): a refused skill can still say approved.
  if (skill.problem) return `Not usable: ${visiblePath(skill.problem)}`;
  if (RESERVED.has(skill.name)) return TAKEN;
  if (skill.state === "approved" || skill.state === "auto_approved") return "";
  return skill.state === "changed" ? CHANGED : NOT_APPROVED;
}

export function roomRow(skill: RoomSkill): CommandRow {
  const shown = visiblePath(skill.name);
  const reason = roomReason(skill, shown);
  return {
    name: shown,
    kind: "skill",
    description: visiblePath(skill.description),
    summary: "",
    summaryFromDescription: false,
    aliases: [],
    source: "room",
    path: `room:${skill.name}`,
    unique: true,
    supported: reason === "",
    reason,
  };
}

/** Your own skills out of Main's rows: its session and prompt commands aren't offered here. */
export function yourRows(rows: CommandRow[]): CommandRow[] {
  return rows
    .filter((row) => row.kind === "skill")
    .map((row) => (RESERVED.has(row.name) ? { ...row, supported: false, reason: TAKEN } : row));
}
