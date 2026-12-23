// Which tool groups are open, kept per browser in localStorage (G1 plan, decision 6): open or
// closed is a view choice of this device, not server data. Blocked or malformed storage reads as
// everything collapsed.
import { useState } from "react";

export const OPEN_GROUPS_KEY = "signal.scheduler.openGroups";
const MAX_OPEN = 50;
const TOOL_ID = /^[a-z0-9-]{1,64}$/;

export interface OpenGroups {
  isOpen: (tool: string) => boolean;
  toggle: (tool: string) => void;
}

/** The stored tool ids: only well-formed ids, capped; anything else reads as none. */
function readOpen(): string[] {
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(OPEN_GROUPS_KEY) ?? "[]");
    if (!Array.isArray(stored)) return [];
    const ids = stored.filter((id): id is string => typeof id === "string" && TOOL_ID.test(id));
    return ids.slice(0, MAX_OPEN);
  } catch {
    return [];
  }
}

/** The open groups and a toggle for one. */
export function useOpenGroups(): OpenGroups {
  const [open, setOpen] = useState<string[]>(readOpen);
  const toggle = (tool: string) => {
    const next = open.includes(tool) ? open.filter((id) => id !== tool) : [...open, tool];
    setOpen(next);
    try {
      localStorage.setItem(OPEN_GROUPS_KEY, JSON.stringify(next.slice(-MAX_OPEN)));
    } catch {
      // Storage is blocked: the choice still holds for this page load.
    }
  };
  return { isOpen: (tool) => open.includes(tool), toggle };
}
