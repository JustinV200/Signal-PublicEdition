// The words and marks of the brief page (ds4 comms spec 5): the section heads, a kind as a word
// and a shape, the You line and the tab words. Pure.
import type { MarkShape } from "../../../ui";
import { clockOf, weekdayOf } from "../shared";
import type { BriefData, You } from "./parse";

/** The brief's sections in its order, with their heads. Mirrors `SECTION_LABELS` in
 * packages/brief/src/signal_brief/compose/brief.py (not in that package's public API). */
export const SECTIONS: readonly (readonly [string, string])[] = [
  ["waiting", "Waiting on you"],
  ["decision", "Decided for you"],
  ["heads_up", "Heads up"],
  ["new", "New"],
  ["done", "Done"],
];

/** A mark and the short word for an entry kind or the You state. */
export interface Look {
  shape: MarkShape;
  word: string;
}

const KIND_LOOKS: Record<string, Look> = {
  waiting: { shape: "diamond", word: "waiting" },
  decision: { shape: "square", word: "decision" },
  heads_up: { shape: "half", word: "heads up" },
  new: { shape: "disc", word: "new" },
  done: { shape: "check", word: "done" },
};

/** An entry kind's mark and word; an unknown kind reads as its own word. */
export function kindLook(kind: string): Look {
  return KIND_LOOKS[kind] ?? { shape: "disc", word: kind || "entry" };
}

/** Entries past the bookmark (an open wait the owner already saw doesn't count). */
export function newCount(view: BriefData): number {
  return view.entries.filter((entry) => entry.seq > view.through).length;
}

/** The tab's words: open, non-stale waits beat new entries; "" for nothing. */
export function briefTabWords(view: BriefData): string {
  if (view.needsYou > 0) return `${view.needsYou} waiting`;
  const fresh = newCount(view);
  return fresh > 0 ? `${fresh} new` : "";
}

/** The You line: the state as a mark and a word, then the facts after it. */
export function youLook(you: You): Look & { facts: string } {
  if (you.state === "away") {
    const until = you.endsAt ? `until ${weekdayOf(you.endsAt)} ${clockOf(you.endsAt)}` : "";
    const note = you.note ? `"${you.note}"` : "";
    const parts = [until, note, "sessions keep working and hold things here"];
    return { shape: "square", word: "Away", facts: parts.filter(Boolean).join(" · ") };
  }
  if (you.state === "asleep") {
    return { shape: "half", word: "Asleep", facts: "sleep mode · ends when you wake the PC" };
  }
  return { shape: "disc", word: "Here", facts: "away mode off" };
}
