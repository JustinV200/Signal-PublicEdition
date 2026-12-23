// The Whiteboard page's one open confirm (ds6 spec 0): a button asks the console's confirm
// rule (`confirmPrompt`, unchanged: Full calibrate, and a load or non-todo redraw over a
// drawing); a question replaces the buttons in place, no question runs the action at once.
// `key` says where the question belongs (the head, or a board row), so it only shows there.
import { useCallback, useState } from "react";
import type { ActionArgs, ActionName } from "../../../api";
import { confirmPrompt, useStore } from "../../../state";

/** The question being asked and what Yes does. */
export interface OpenConfirm {
  key: string;
  question: string;
  run: () => void;
}

export interface BoardConfirm {
  confirm: OpenConfirm | null;
  /** Runs `action` at once, or asks first; `key` is where the question shows. */
  ask: (key: string, action: ActionName, args?: ActionArgs) => void;
  close: () => void;
}

/** The page's confirm state. */
export function useBoardConfirm(): BoardConfirm {
  const { state, sender } = useStore();
  const board = state.server?.board;
  const [confirm, setConfirm] = useState<OpenConfirm | null>(null);
  const ask = useCallback(
    (key: string, action: ActionName, args?: ActionArgs) => {
      const question = confirmPrompt(action, args, board);
      const run = () => void sender.runAction(action, args);
      if (question) setConfirm({ key, question, run });
      else run();
    },
    [board, sender],
  );
  const close = useCallback(() => setConfirm(null), []);
  return { confirm, ask, close };
}
