// Which code the recovery pane shows. Decided once each time it opens; the code on screen
// doesn't change until the pane is closed and opened again.
import { useEffect, useState } from "react";
import { UnauthorizedError } from "../../../../api/client";
import { readErrorOf, useRoomHead } from "../../../../rooms";
import { useStore } from "../../../../state";
import { codeAfterRead, firstStep, heldCodeOf, useHeldCode } from "./held";
import type { HeadSays, ShownCode } from "./held";
import { readCode } from "./readCode";

export type CodeView =
  | { kind: "reading" }
  | { kind: "failed"; why: string }
  | { kind: "none" }
  | { kind: "code"; shown: ShownCode };

function useHeadSays(room: string): HeadSays {
  const { data, error } = useRoomHead(room);
  if (data) return data.recoveryCodeWaiting ? "waiting" : "none";
  return error ? "unread" : "pending";
}

const viewOf = (shown: ShownCode | null): CodeView =>
  shown ? { kind: "code", shown } : { kind: "none" };

export function useShownCode(room: string, name: string): { view: CodeView; retry(): void } {
  const step = firstStep(useHeldCode(room) !== null, useHeadSays(room));
  const [decided, setDecided] = useState<"wait" | "read" | "held">("wait");
  const [view, setView] = useState<CodeView>({ kind: "reading" });
  const [attempt, setAttempt] = useState(0);
  const { dispatch } = useStore();

  // Latched during render, so a later change of the head or the store changes nothing.
  if (decided === "wait" && step !== "wait") {
    setDecided(step);
    if (step === "held") setView(viewOf(codeAfterRead(null, heldCodeOf(room))));
  }

  useEffect(() => {
    if (decided !== "read") return;
    let isStale = false;
    // A code already held is never hidden behind a failed read.
    const fail = (why: string) => {
      const held = codeAfterRead(null, heldCodeOf(room));
      setView(held ? viewOf(held) : { kind: "failed", why });
    };
    readCode(room, name).then(
      (reply) => {
        if (isStale) return;
        if (reply.kind !== "done") return fail(reply.words);
        const read = reply.recoveryCode
          ? { code: reply.recoveryCode, key: reply.recoveryKey }
          : null;
        setView(viewOf(codeAfterRead(read, heldCodeOf(room))));
      },
      (error: unknown) => {
        if (error instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
        else if (!isStale) fail(readErrorOf(error).error);
      },
    );
    return () => {
      isStale = true;
    };
  }, [decided, attempt, room, name, dispatch]);

  return {
    view,
    retry: () => {
      setView({ kind: "reading" });
      setAttempt((count) => count + 1);
    },
  };
}
