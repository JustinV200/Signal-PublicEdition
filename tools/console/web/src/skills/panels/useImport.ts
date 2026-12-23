// The Import panel's state (ds2 3.1, 3.2): the kind and where, a refusal in words, and the
// name-clash step. A taken name is refused at import (before anything is quarantined), so the
// panel asks for a new name or Replace and re-sends the import with it.
import { useState } from "react";
import { importSkill } from "../../api";
import type { Clash, ImportRequest } from "../../api";
import { renameProblem } from "./importModel";
import type { ClashPick, ImportKind } from "./importModel";

/** The name offered when a clash first shows: the taken one plus this suffix. */
const RENAME_SUFFIX = "-2";

export interface ImportState {
  kind: ImportKind;
  where: string;
  /** The clash the server reported, with its words; null when none. */
  clash: { clash: Clash; reason: string } | null;
  /** What goes in the Rename field. */
  renameField: string;
  pick: ClashPick | null;
  error: string;
  isBusy: boolean;
}

const START: ImportState = {
  kind: "folder",
  where: "",
  clash: null,
  renameField: "",
  pick: null,
  error: "",
  isBusy: false,
};

function body(state: ImportState): ImportRequest {
  const request: ImportRequest = { kind: state.kind, source: state.where.trim() };
  if (state.pick?.kind === "rename") request.name = state.pick.name;
  if (state.pick?.kind === "replace") request.replace = true;
  return request;
}

/** True when Review can be sent: a path or URL, and (on a clash) a valid choice. */
export function canSubmit(state: ImportState): boolean {
  if (!state.where.trim() || state.isBusy) return false;
  if (!state.clash) return true;
  if (!state.pick) return false;
  return state.pick.kind === "replace" || renameProblem(state.pick.name) === "";
}

/** The panel's state and actions; `onImported` runs when a waiting import is made. */
export function useImport(onImported: (name: string, isRenamed: boolean) => void) {
  const [state, setState] = useState<ImportState>(START);
  const patch = (change: Partial<ImportState>) =>
    setState((current) => ({ ...current, ...change }));

  const submit = async () => {
    if (!canSubmit(state)) return;
    patch({ isBusy: true, error: "" });
    try {
      const result = await importSkill(body(state));
      if (result.kind === "imported") {
        setState(START);
        onImported(result.name, state.pick?.kind === "rename");
      } else if (result.kind === "clash") {
        patch({
          isBusy: false,
          clash: { clash: result.clash, reason: result.reason },
          renameField: `${result.clash.name}${RENAME_SUFFIX}`,
          pick: null,
        });
      } else {
        patch({ isBusy: false, error: result.reason });
      }
    } catch (failure) {
      patch({ isBusy: false, error: failure instanceof Error ? failure.message : String(failure) });
    }
  };

  return {
    state,
    setKind: (kind: ImportKind) => patch({ kind, error: "", clash: null, pick: null }),
    setWhere: (where: string) => patch({ where, error: "", clash: null, pick: null }),
    // Typing in the Rename field picks Rename, as clicking its radio does.
    setRenameField: (renameField: string) =>
      patch({ renameField, pick: { kind: "rename", name: renameField } }),
    pickRename: () => patch({ pick: { kind: "rename", name: state.renameField } }),
    pickReplace: () => patch({ pick: { kind: "replace" } }),
    submit: () => void submit(),
  };
}
