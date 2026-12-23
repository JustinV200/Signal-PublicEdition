// Your own join, from the summary to being let in (spec 6.2, 6.3, contract Amendments 4, 8, 9).
import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import type { JoinState } from "../../../../api/rooms";
import { ActionLine, look, plainName } from "../../../../rooms";
import { Button } from "../../../../ui";
import { closePlace, openRoom, openTab, useStillHere } from "../nav";
import type { PlaceProps } from "../nav";
import { useCancelJoin } from "./cancel/useCancelJoin";
import { paneView } from "./paneView";
import type { PaneViewKind } from "./paneView";
import { StageView } from "./StageView";
import { SummaryStep } from "./SummaryStep";
import { useJoin } from "./useJoin";
import { WaitingView } from "./WaitingView";

/** Long enough to read `You're in` before the room opens. */
const OPEN_AFTER_MS = 1000;
/** The screens that always offer a plain `Close` themselves. */
const HAS_CLOSE: readonly PaneViewKind[] = ["reading", "failed", "unknown"];

/** What this pane has seen and been asked to do since it opened. */
function useMemory(join: JoinState | null) {
  const [memory, setMemory] = useState({
    isLooking: false,
    askedCancel: false,
    wasWithdrawn: false,
    reportWords: "",
  });
  const keep = (over: Partial<typeof memory>) => setMemory((held) => ({ ...held, ...over }));
  if (join?.stage === "withdrawn" && !memory.wasWithdrawn) keep({ wasWithdrawn: true });
  return { memory, keep };
}

/** Says the list has moved on when the stage does, and opens the room once you're let in. */
function useFollowStage(room: string, kind: PaneViewKind, refreshList: () => void): void {
  const mark = useStillHere();
  useEffect(() => {
    if (kind !== "reading" && kind !== "failed") refreshList();
    if (kind !== "joined") return;
    const stillHere = mark();
    const timer = setTimeout(() => {
      if (stillHere()) openRoom(room);
    }, OPEN_AFTER_MS);
    return () => clearTimeout(timer);
  }, [room, kind, mark, refreshList]);
}

type Memory = ReturnType<typeof useMemory>;

interface BodyProps {
  room: string;
  kind: PaneViewKind;
  join: JoinState | null;
  name: string;
  why: string;
  /** The last read failed. */
  isStale: boolean;
  memory: Memory["memory"];
  keep: Memory["keep"];
  isCancelling: boolean;
  cancel(): void;
  confirmed(join: JoinState, reportWords: string): void;
  reload(): void;
}

/** The screen for where the join stands. */
function JoiningBody(props: BodyProps): ReactNode {
  const { room, kind, join, keep, cancel } = props;
  if (kind === "summary") {
    if (!join) return null;
    const isBack = join.stage === "withdrawn";
    return (
      <SummaryStep
        key={join.stage}
        join={join}
        cancelLabel={isBack ? "Back" : join.stage === "confirm_again" ? "Leave" : "Cancel"}
        // `Back` calls nothing: the request is already cancelled.
        onCancel={isBack ? () => keep({ isLooking: false }) : cancel}
        onConfirmed={props.confirmed}
        reload={props.reload}
      />
    );
  }
  if (kind === "waiting") {
    if (!join) return null;
    return (
      <WaitingView
        join={join}
        isStale={props.isStale}
        isCancelling={props.isCancelling}
        onCancel={cancel}
      />
    );
  }
  return (
    <StageView
      kind={kind}
      join={join}
      name={props.name}
      why={props.why}
      wasWithdrawn={props.memory.wasWithdrawn}
      isCancelling={props.isCancelling}
      on={{
        retry: props.reload,
        cancel,
        close: closePlace,
        lookAgain: () => keep({ isLooking: true }),
        leaveRoom: () => openTab(room, "settings", "leave"),
        openRoom: () => openRoom(room),
      }}
    />
  );
}

export function JoiningPane({ place, refreshList }: PlaceProps<"joining">): ReactNode {
  const { room } = place;
  const { join, error, set, reload } = useJoin(room);
  const { memory, keep } = useMemory(join);
  const { action, cancel: sendCancel } = useCancelJoin(room, { refreshList, reload });
  const kind = paneView({ join, error, ...memory });
  useFollowStage(room, kind, refreshList);
  const name = join?.name || place.name;
  const cancel = () => {
    keep({ askedCancel: true });
    sendCancel();
  };
  const confirmed = (next: JoinState, reportWords: string) => {
    set(next);
    keep({
      isLooking: false,
      askedCancel: false,
      wasWithdrawn: false,
      ...(reportWords && { reportWords }),
    });
    refreshList();
  };

  return (
    <div className={look.form}>
      {/* The summary brings its own heading. */}
      {!(kind === "summary") && <h3 tabIndex={-1}>Joining {plainName(name)}</h3>}
      {memory.reportWords && (
        <p className={look.line} role="status">
          <span className={look.warn}>
            ! Your join report picks weren&apos;t saved: {memory.reportWords}
          </span>
        </p>
      )}
      <JoiningBody
        kind={kind}
        join={join}
        name={name}
        why={error?.error ?? ""}
        isStale={error !== null}
        memory={memory}
        isCancelling={action.isPending}
        keep={keep}
        cancel={cancel}
        confirmed={confirmed}
        reload={reload}
        room={room}
      />
      <ActionLine action={action} />
      {/* A cancel that failed never leaves you stuck. */}
      {action.outcome && !HAS_CLOSE.includes(kind) && (
        <div className={look.buttons}>
          <Button onClick={closePlace}>Close</Button>
        </div>
      )}
    </div>
  );
}
