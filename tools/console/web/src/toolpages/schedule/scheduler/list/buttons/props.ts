// What every source's button group takes (one shape, so the dispatcher passes it through).
import type { ScheduleRow } from "../../data/types";
import type { Nav } from "../hooks/useNav";
import type { RowActions } from "../hooks/useRowActions";

export interface RowButtonsProps {
  row: ScheduleRow;
  /** The health check's words while writes are off; undefined while they're on. */
  writesOff: string | undefined;
  actions: RowActions;
  nav: Nav;
  /** Opens the form on this row. */
  onEdit: () => void;
  /** The agent's name for a wait's confirm (the row's source word). */
  agentName: string;
  /** Windows or Linux: whose task a setup row's Remove names in its tooltip. */
  platform: "windows" | "linux";
  isHistoryOpen: boolean;
  onToggleHistory: () => void;
}

/** A button's `Working…` state: this row is running one of `verbs`. */
export const isPending = (actions: RowActions, row: ScheduleRow, ...verbs: string[]): boolean => {
  const running = actions.pending.get(row.key);
  return running !== undefined && verbs.includes(running);
};
