// The Whiteboard's Advanced block (ds6 spec 2): daemon, projector page, camera (with the link to
// where its live picture is), board size and morning run as facts; the saves folder and daemon
// log with Copy; and `Stop whiteboard` with its outcome. Stop needs no confirm (the next board
// call starts it again) and is off while the daemon isn't running. No port or token.
import { useCallback, useMemo } from "react";
import type { ActionName } from "../../../api";
import { isDict, stringOr } from "../../../api";
import { usePendingActions, useStore } from "../../../state";
import { Button } from "../../../ui";
import type { AdvancedData } from "../../frame";
import { ActionOutcome } from "../shared/ActionOutcome";
import shared from "../shared/hardware.module.css";
import { PathRow } from "../shared/PathRow";
import { useActionOutcome } from "../shared/useActionOutcome";
import { isStopSlot, WHITEBOARD_ACTIONS } from "./boardActions";
import { advancedFacts } from "./boardFacts";

const STOP_CAPTION =
  "Closes the projector page and frees the camera; the next board call starts it again.";
const RUN_TIMES_ID = "RunTimes";

/** The block. */
export function WhiteboardAdvanced({ data }: { data: AdvancedData }) {
  const { state, dispatch, sender } = useStore();
  const pending = usePendingActions();
  const board = state.server?.board;
  const request = useCallback((action: ActionName) => void sender.runAction(action), [sender]);
  const outcome = useActionOutcome(WHITEBOARD_ACTIONS, isStopSlot, request);
  const paths = useMemo(() => {
    const extra = isDict(data.extra) ? data.extra : {};
    return {
      saves: stringOr(extra.saves_folder, ""),
      log: stringOr(extra.daemon_log, ""),
    };
  }, [data.extra]);
  const runTimes = data.settings.find((row) => row.id === RUN_TIMES_ID)?.value;
  return (
    <div className={shared.advanced}>
      <dl className={shared.facts}>
        {advancedFacts(board, runTimes).map((fact) => (
          <FactRow key={fact.label} label={fact.label} value={fact.value}>
            {fact.label === "Camera" && (
              <Button onClick={() => dispatch({ type: "view", view: "system" })}>
                Open camera: Settings &gt; Advanced &gt; Devices
              </Button>
            )}
          </FactRow>
        ))}
        <PathRow label="Saves folder" path={paths.saves} />
        <PathRow label="Daemon log" path={paths.log} />
      </dl>
      <div className={shared.outcome}>
        <Button
          onClick={() => request("board.stop")}
          pending={pending.has("board.stop")}
          disabledReason={board?.online ? undefined : "it isn't running"}
        >
          Stop whiteboard
        </Button>
        <ActionOutcome {...outcome} />
      </div>
      <p className={shared.caption}>{STOP_CAPTION}</p>
    </div>
  );
}

function FactRow({
  label,
  value,
  children,
}: {
  label: string;
  value: string;
  children?: React.ReactNode;
}) {
  return (
    <>
      <dt>{label}</dt>
      <dd>
        {value}
        {children}
      </dd>
    </>
  );
}
