// Every joining screen but the summary and the wait: one line and its way out. The daemon's
// words for a stage are drawn as text.
import type { ReactNode } from "react";
import type { JoinState } from "../../../../api/rooms";
import { keyedName, look, plainName } from "../../../../rooms";
import { Button, Mark } from "../../../../ui";
import type { MarkShape } from "../../../../ui";
import type { PaneViewKind } from "./paneView";

export interface StageActions {
  retry(): void;
  /** Cancels, and closes only once the daemon says the join is gone. */
  cancel(): void;
  close(): void;
  lookAgain(): void;
  leaveRoom(): void;
  openRoom(): void;
}

export interface StageProps {
  kind: Exclude<PaneViewKind, "summary" | "waiting">;
  join: JoinState | null;
  name: string;
  /** The failed read's words. */
  why: string;
  /** This pane last showed `withdrawn`. */
  wasWithdrawn: boolean;
  isCancelling: boolean;
  on: StageActions;
}

const Line = ({ shape, children }: { shape: MarkShape; children: ReactNode }) => (
  <p className={look.lead} role="status">
    <Mark shape={shape} /> {children}
  </p>
);

/** The words, and the buttons that lead out. Buttons are `[label, run]`. */
function partsOf(props: StageProps): [MarkShape, ReactNode, [string, () => void][]] {
  const { kind, join, why, wasWithdrawn, on } = props;
  const name = plainName(props.name);
  const text = join?.text ?? "";
  const close: [string, () => void] = ["Close", on.close];
  // Where the stage isn't known, leaving must not withdraw a request: `Close` sends nothing.
  const leave: [string, () => void][] = [["Cancel request", on.cancel], close];
  switch (kind) {
    case "reading":
      return ["half", "Reading the room…", leave];
    case "failed":
      return ["cross", `Couldn't read the room: ${why}`, [["Try again", on.retry], ...leave]];
    case "unknown":
      return [
        "cross",
        "Couldn't check where this request stands.",
        [["Check again", on.retry], ...leave],
      ];
    case "gone":
      return ["square", `You're not in ${name}, and no request is open.`, [close]];
    case "withdrawn":
      return [
        "half",
        "You cancelled this request, but members can still vote on it. If they approve it, this PC leaves by itself.",
        [["Look at the room again", on.lookAgain], close],
      ];
    case "denied": {
      const by = join?.deniedBy;
      const words = by
        ? `${keyedName(by)} denied the request. You're not in ${name}.`
        : `Your request was denied. You're not in ${name}.`;
      return ["cross", words, [["Close", on.cancel]]];
    }
    case "refused":
      return ["cross", text || "Your request was refused.", [["Close", on.cancel]]];
    case "left": {
      const words = wasWithdrawn
        ? `Members approved the request after you cancelled it, so this PC left ${name}.`
        : text || "You left this room.";
      return ["square", words, [close]];
    }
    case "removed":
      return ["square", text || "You were removed from this room.", [close]];
    case "ended":
      return ["square", "This room has ended.", [close]];
    case "joined":
      return ["check", `You're in. Opening ${name}…`, []];
    case "letIn":
      return [
        "diamond",
        `You were let in before the cancel went through. You're a member of ${name}.`,
        [
          ["Leave room", on.leaveRoom],
          ["Open room", on.openRoom],
        ],
      ];
  }
}

export function StageView(props: StageProps): ReactNode {
  const [shape, words, buttons] = partsOf(props);
  return (
    <div className={look.form}>
      <Line shape={shape}>{words}</Line>
      {buttons.length > 0 && (
        <div className={look.buttons}>
          {buttons.map(([label, run]) => (
            <Button
              key={label}
              pending={props.isCancelling && run === props.on.cancel}
              onClick={run}
            >
              {label}
            </Button>
          ))}
        </div>
      )}
    </div>
  );
}
