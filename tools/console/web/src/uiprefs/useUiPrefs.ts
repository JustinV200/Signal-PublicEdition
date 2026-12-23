// The page's UI choices in the store: read once after sign-in (App's gate waits for
// the read), and saved from Settings > Advanced. A failed read falls back to the
// default windows, so a server without the route still opens a working page.
import { useCallback, useEffect, useState } from "react";
import { DEFAULT_UI_PREFS, getUiPrefs, saveUiPrefs, UnauthorizedError } from "../api";
import type { UiPrefs } from "../api";
import { useStore } from "../state";

/** Reads the choices into the store while signed in and none are there yet. */
export function useLoadUiPrefs(): void {
  const { state, dispatch } = useStore();
  const isNeeded = state.auth === "in" && state.uiPrefs === null;
  useEffect(() => {
    if (!isNeeded) return;
    let isCurrent = true;
    getUiPrefs()
      .catch((failure: unknown) => {
        if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
        // The default windows are the safe fallback.
        console.error("couldn't read the UI choices", failure);
        return DEFAULT_UI_PREFS;
      })
      .then((prefs) => {
        if (isCurrent) dispatch({ type: "uiPrefs", prefs });
      });
    return () => {
      isCurrent = false;
    };
  }, [isNeeded, dispatch]);
}

export interface UiPrefsSaver {
  prefs: UiPrefs;
  isSaving: boolean;
  /** Why the last save failed, in the server's words; null when it worked. */
  problem: string | null;
  /** Saves `changes`; resolves true once saved (the store has the new choices). */
  save: (changes: Partial<UiPrefs>) => Promise<boolean>;
}

/** The saved choices and a save that keeps the store in step. */
export function useSaveUiPrefs(): UiPrefsSaver {
  const { state, dispatch } = useStore();
  const [isSaving, setIsSaving] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const save = useCallback(
    async (changes: Partial<UiPrefs>) => {
      setIsSaving(true);
      setProblem(null);
      try {
        dispatch({ type: "uiPrefs", prefs: await saveUiPrefs(changes) });
        return true;
      } catch (failure) {
        if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
        setProblem(failure instanceof Error ? failure.message : String(failure));
        return false;
      } finally {
        setIsSaving(false);
      }
    },
    [dispatch],
  );
  return { prefs: state.uiPrefs ?? DEFAULT_UI_PREFS, isSaving, problem, save };
}
