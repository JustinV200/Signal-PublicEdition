// Which agents' subagent lists the owner opened, kept per browser in localStorage. Open or
// closed is a view choice of this device; blocked or bad storage reads as all collapsed
// (the default).
import { safeStorage } from "./toolSwitchRows";

export const OPEN_SUBAGENTS_KEY = "signal-console-open-subagents";
/** Most ids kept; past it the oldest opens are forgotten (those lists start collapsed again). */
export const MAX_OPEN_SUBAGENTS = 100;
/** Longest id kept; the daemon's ids are far shorter, this only rejects junk. */
const MAX_ID_CHARS = 200;

function isAgentId(value: unknown): value is string {
  return typeof value === "string" && value.length > 0 && value.length <= MAX_ID_CHARS;
}

/** The saved open agent ids, oldest first; [] when storage is null, blocked, missing, not JSON or not a list. Entries that aren't non-empty strings of at most MAX_ID_CHARS are dropped. */
export function loadOpenSubagents(
  storage: Pick<Storage, "getItem"> | null = safeStorage(),
): string[] {
  try {
    const saved: unknown = JSON.parse(storage?.getItem(OPEN_SUBAGENTS_KEY) ?? "[]");
    return Array.isArray(saved) ? saved.filter(isAgentId) : [];
  } catch {
    // Blocked storage or not JSON: everything reads as collapsed.
    return [];
  }
}

/** Opens or closes `agentId`'s list in storage: reads the saved list fresh, removes `agentId`, appends it when `isOpen`, keeps the newest MAX_OPEN_SUBAGENTS, saves. A refusing storage is ignored (the choice lasts until reload). */
export function setSubagentsOpen(
  agentId: string,
  isOpen: boolean,
  storage: Pick<Storage, "getItem" | "setItem"> | null = safeStorage(),
): void {
  // Read fresh so two rows toggled one after the other never overwrite each other.
  const kept = loadOpenSubagents(storage).filter((id) => id !== agentId);
  const next = (isOpen ? [...kept, agentId] : kept).slice(-MAX_OPEN_SUBAGENTS);
  try {
    storage?.setItem(OPEN_SUBAGENTS_KEY, JSON.stringify(next));
  } catch {
    // Storage full or blocked: the choice lasts until reload.
  }
}
