// The tab row's last known tool switch rows, kept in localStorage so a cold console open
// draws the tool tabs at once instead of waiting for GET /api/tools/switches. The real
// read replaces them a moment later. Reads and writes are in try/catch: blocked storage
// only means no saved rows.
import { parseToolSwitchRows } from "../../api";
import type { ToolSwitchRow } from "../../api";

export const STORAGE_KEY = "signal-console-tool-switch-rows";

/** `localStorage`, or null when the browser blocks it. */
export function safeStorage(): Storage | null {
  try {
    return localStorage;
  } catch {
    return null;
  }
}

/** The saved rows; null when none were saved or the value is empty or bad. */
export function loadToolSwitchRows(
  storage: Pick<Storage, "getItem"> | null = safeStorage(),
): ToolSwitchRow[] | null {
  try {
    const raw = storage?.getItem(STORAGE_KEY);
    const rows = raw ? parseToolSwitchRows(JSON.parse(raw)) : [];
    return rows.length > 0 ? rows : null;
  } catch {
    return null;
  }
}

/** Saves `rows` for the next cold open; storage that refuses is ignored. */
export function saveToolSwitchRows(
  rows: readonly ToolSwitchRow[],
  storage: Pick<Storage, "setItem"> | null = safeStorage(),
): void {
  try {
    storage?.setItem(STORAGE_KEY, JSON.stringify(rows));
  } catch {
    // Storage full or blocked: the next open just waits for the server.
  }
}
