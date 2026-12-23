// Reads the live list behind one settings Select ("<tool>/<source>", e.g. "audiohub/voices")
// once, when its field mounts: the tool's page provider reads its own CLI or files, so the
// console never reads the list on a timer. A 401 signs the page out, as the frame's reads do.
import { useEffect, useState } from "react";
import { getToolChoices, UnauthorizedError } from "../../../api";
import type { ChoiceList } from "../../../api";
import { useStore } from "../../../state";

export type ChoicesState =
  { kind: "reading" } | { kind: "ok"; list: ChoiceList } | { kind: "failed"; words: string };

/** Nothing to read: the field has no live list. */
const NO_LIST: ChoicesState = { kind: "ok", list: { options: [], missing: "", empty: "" } };

/** Reads `from` once on mount; a null `from` reads nothing (kind "ok", empty list). */
export function useSettingChoices(from: string | null): ChoicesState {
  const { dispatch } = useStore();
  const [state, setState] = useState<ChoicesState>(from ? { kind: "reading" } : NO_LIST);
  useEffect(() => {
    if (!from) return;
    const [tool = "", ...rest] = from.split("/");
    let isCurrent = true;
    const land = (next: ChoicesState) => {
      if (isCurrent) setState(next);
    };
    getToolChoices(tool, rest.join("/")).then(
      (part) =>
        land(
          part.ok ? { kind: "ok", list: part.data } : { kind: "failed", words: part.error.error },
        ),
      (failure: unknown) => {
        if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
        land({
          kind: "failed",
          words: failure instanceof Error ? failure.message : String(failure),
        });
      },
    );
    return () => {
      isCurrent = false; // a result that lands after unmount is dropped
    };
  }, [from, dispatch]);
  return state;
}
