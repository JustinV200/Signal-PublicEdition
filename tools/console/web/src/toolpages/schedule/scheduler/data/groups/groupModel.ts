// The Scheduler list's sections and tool groups (G1 plan, decisions 1-4). Pure: rows in, sections
// out. A tool's contract rows and its setup task fold into one group per tool; scheduler items,
// agent waits and error rows stay plain entries.
import type { ListRow, ScheduleRow } from "../types";

export type SectionId = "yours" | "waits" | "tools";
export const SECTION_ORDER: readonly SectionId[] = ["yours", "waits", "tools"];
export const SECTION_TITLES: Record<SectionId, string> = {
  yours: "Your schedules",
  waits: "Agent waits",
  tools: "Tool schedules",
};

export interface GroupSummary {
  partCount: number;
  /** The earliest parseable next run among the parts (ISO as sent), or null. */
  nextRun: string | null;
  /** Every part is a logon task (so "no next run" would mislead). */
  isAllLogon: boolean;
  pausedCount: number;
  failingCount: number;
  /** Parts whose OS task was changed outside Signal (`changedOutside`). */
  outsideCount: number;
}

export interface ToolGroup {
  kind: "group";
  key: string;
  tool: string;
  title: string;
  /** In the incoming order. */
  parts: ScheduleRow[];
  summary: GroupSummary;
}

export type SectionEntry = ListRow | ToolGroup;
export interface RowSection {
  id: SectionId;
  title: string;
  entries: SectionEntry[];
}

const SETUP_PREFIX = /^Signal\s+/;

/** Which section a row lists in: scheduler → yours, agent → waits, tool and setup → tools. */
export function sectionOf(row: ListRow): SectionId {
  if (row.source === "scheduler") return "yours";
  return row.source === "agent" ? "waits" : "tools";
}

/** A part that is failing: its last run failed, or its task is missing. */
export function isFailing(row: ScheduleRow): boolean {
  return row.lastRun?.result === "failed" || row.state === "missing";
}

/**
 * The group's title: a tool part's registry name, else a part's tool name (setup rows), else the
 * setup task's name without `Signal `, else the tool id.
 */
export function groupTitle(parts: readonly ScheduleRow[]): string {
  const toolPart = parts.find((part) => part.source === "tool");
  if (toolPart?.sourceLabel) return toolPart.sourceLabel;
  const named = parts.find((part) => part.toolName);
  if (named) return named.toolName;
  const name = (parts[0]?.name ?? "").replace(SETUP_PREFIX, "").trim();
  if (name) return name.charAt(0).toUpperCase() + name.slice(1);
  return parts[0]?.tool ?? "";
}

/** The counts and the soonest next run. */
export function summarizeGroup(parts: readonly ScheduleRow[]): GroupSummary {
  let nextRun: string | null = null;
  let soonest = Infinity;
  for (const part of parts) {
    const time = part.nextRun ? Date.parse(part.nextRun) : NaN;
    if (Number.isNaN(time) || time >= soonest) continue;
    soonest = time;
    nextRun = part.nextRun;
  }
  return {
    partCount: parts.length,
    nextRun,
    isAllLogon: parts.length > 0 && parts.every((part) => part.isLogon),
    pausedCount: parts.filter((part) => part.state === "paused").length,
    failingCount: parts.filter(isFailing).length,
    outsideCount: parts.filter((part) => part.changedOutside).length,
  };
}

function newGroup(tool: string): ToolGroup {
  return {
    kind: "group",
    key: `group:${tool}`,
    tool,
    title: "",
    parts: [],
    summary: summarizeGroup([]),
  };
}

/** The tool a row folds into a group under, or null when it stays a plain entry. */
function groupToolOf(row: ListRow): string | null {
  if (row.kind !== "row" || (row.source !== "tool" && row.source !== "setup")) return null;
  return row.tool || null;
}

/**
 * The sections in SECTION_ORDER, empty ones dropped. Tool and setup rows that name a tool fold into
 * one group per tool, placed where the tool's first row was; everything else stays as it is.
 */
export function groupRows(rows: readonly ListRow[]): RowSection[] {
  const entries: Record<SectionId, SectionEntry[]> = { yours: [], waits: [], tools: [] };
  const groups = new Map<string, ToolGroup>();
  for (const row of rows) {
    const section = entries[sectionOf(row)];
    const tool = groupToolOf(row);
    if (row.kind !== "row" || !tool) {
      section.push(row);
      continue;
    }
    let group = groups.get(tool);
    if (!group) {
      group = newGroup(tool);
      groups.set(tool, group);
      section.push(group);
    }
    group.parts.push(row);
  }
  for (const group of groups.values()) {
    group.title = groupTitle(group.parts);
    group.summary = summarizeGroup(group.parts);
  }
  return SECTION_ORDER.filter((id) => entries[id].length > 0).map((id) => ({
    id,
    title: SECTION_TITLES[id],
    entries: entries[id],
  }));
}

/**
 * Whether a group shows open, and whether a click on its title only dismisses a save's pin.
 * A just-saved part forces its group open for this render (not stored); the first click then
 * dismisses that instead of toggling, so it does something visible and stores nothing.
 */
export function groupOpenState(input: {
  isStored: boolean;
  hasPin: boolean;
  isDismissed: boolean;
}): { isOpen: boolean; isDismissClick: boolean } {
  const isForced = input.hasPin && !input.isDismissed;
  return { isOpen: input.isStored || isForced, isDismissClick: isForced };
}
