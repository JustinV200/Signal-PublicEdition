// The Allowed commands block's working list (ds7 6): the saved list, the draft the owner edits,
// and the one write. Add, edit and Remove change only the draft; `submit` sends it to the
// desktop dialog and waits for the owner's answer (up to about 2 minutes), then re-reads the
// saved list on success. Nothing here saves without that dialog.
import { useCallback, useEffect, useRef, useState } from "react";
import type { AdvancedView, CommandList } from "./commandsModel";
import { isSameList } from "./commandsModel";
import { approveList, readSavedCommands } from "./approveWords";

export interface CommandsState {
  /** The saved side (what the scheduler holds), re-read after an approval. */
  view: AdvancedView;
  draft: CommandList;
  setDraft: (list: CommandList) => void;
  /** Whether the draft differs from the saved list. */
  isChanged: boolean;
  discard: () => void;
  /** Sends `draft` (or the saved list, for Approve) to the desktop dialog. */
  submit: (list: CommandList) => Promise<void>;
  isWaiting: boolean;
  /** Edits and writes are off: the saved list hasn't been re-read yet, or the dialog is up. */
  isLocked: boolean;
  /** The result line; "" before the first try. */
  result: string;
  rowErrors: Record<string, string>;
}

/**
 * The list state. `initial` is only the first paint: the frame's snapshot can be older than this
 * block's own last write, so it re-reads the saved list on mount and stays locked until that lands.
 */
export function useCommands(initial: AdvancedView): CommandsState {
  const [view, setView] = useState(initial);
  const [draft, setDraftState] = useState<CommandList>(initial.commands);
  const [isWaiting, setIsWaiting] = useState(false);
  const [isReady, setIsReady] = useState(false);
  const [result, setResult] = useState("");
  const [rowErrors, setRowErrors] = useState<Record<string, string>>({});
  const isLive = useRef(true);
  useEffect(() => {
    isLive.current = true;
    return () => {
      isLive.current = false;
    };
  }, []);

  useEffect(() => {
    void readSavedCommands().then((fresh) => {
      if (!isLive.current) return;
      if (fresh) {
        setView(fresh);
        setDraftState(fresh.commands);
        setIsReady(true);
      } else
        setResult("✗ Couldn't re-read the allowed commands: they stay locked. Reopen Advanced.");
    });
  }, []);

  const setDraft = useCallback((list: CommandList) => {
    setDraftState(list);
    setRowErrors({});
    setResult("");
  }, []);
  const discard = useCallback(() => setDraft(view.commands), [setDraft, view.commands]);

  const submit = useCallback(async (list: CommandList) => {
    setIsWaiting(true);
    setResult("");
    setRowErrors({});
    const outcome = await approveList(list);
    const fresh = outcome.isApproved ? await readSavedCommands() : null;
    if (!isLive.current) return;
    if (fresh) {
      setView(fresh);
      setDraftState(fresh.commands);
    } else if (outcome.isApproved) {
      setView((was) => ({ ...was, commands: list, state: "approved" }));
      setDraftState(list);
    }
    setResult(outcome.words);
    setRowErrors(outcome.rowErrors);
    setIsWaiting(false);
  }, []);

  return {
    view,
    draft,
    setDraft,
    isChanged: !isSameList(draft, view.commands),
    discard,
    submit,
    isWaiting,
    isLocked: isWaiting || !isReady,
    result,
    rowErrors,
  };
}
