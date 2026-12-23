// Which of the joining pane's screens shows. Pure.
import type { JoinState } from "../../../../api/rooms";
import type { ReadError } from "../../../../rooms";

export type PaneViewKind =
  | "reading"
  | "failed"
  /** The daemon says there is no join: nothing left to cancel. */
  | "gone"
  | "summary"
  | "waiting"
  | "withdrawn"
  | "denied"
  | "refused"
  | "left"
  | "removed"
  | "ended"
  | "joined"
  /** Let in although this pane asked to cancel. */
  | "letIn"
  | "unknown";

export interface PaneFacts {
  join: JoinState | null;
  error: ReadError | null;
  /** `Look at the room again` was clicked at `withdrawn`. */
  isLooking: boolean;
  askedCancel: boolean;
}

export function paneView({ join, error, isLooking, askedCancel }: PaneFacts): PaneViewKind {
  // Wins over the last state read, whatever it was.
  if (error?.code === "no_room") return "gone";
  if (!join) return error ? "failed" : "reading";
  switch (join.stage) {
    case "summary":
    case "confirm_again":
      return "summary";
    case "withdrawn":
      return isLooking ? "summary" : "withdrawn";
    case "requested":
    case "syncing":
      return "waiting";
    case "joined":
      return askedCancel ? "letIn" : "joined";
    default:
      return join.stage;
  }
}
