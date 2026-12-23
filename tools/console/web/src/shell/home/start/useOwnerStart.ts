// The page's one start store (module level, so it outlives Home) and the repos the form lists.
import { useEffect, useState, useSyncExternalStore } from "react";
import { ownerStart, ownerStartResult, privateStart } from "../../../api";
import { getRepos } from "../../../api/scheduler";
import type { ReposList } from "./StartForm";
import { StartStore } from "./startStore";
import type { StartView } from "./startStore";

const ID_BYTES = 16;

/** 32 lowercase hex characters. */
function newRequestId(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(ID_BYTES));
  return Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
}

export const startStore = new StartStore({
  start: ownerStart,
  result: ownerStartResult,
  startPrivate: privateStart,
  newId: newRequestId,
  setTimer: (run, ms) => {
    const timer = window.setTimeout(run, ms);
    return () => window.clearTimeout(timer);
  },
});

export function useOwnerStart(): StartView {
  return useSyncExternalStore(startStore.subscribe, startStore.snapshot, startStore.snapshot);
}

const READING = { repos: [], error: "", isReading: true };

/** The repos, read each time the form is shown and on `reread`. */
export function useStartRepos(): ReposList {
  const [read, setRead] = useState<Omit<ReposList, "reread">>(READING);
  const [attempt, setAttempt] = useState(0);
  const reread = () => {
    setRead(READING);
    setAttempt((count) => count + 1);
  };
  useEffect(() => {
    let isCurrent = true;
    getRepos().then(
      (repos) => isCurrent && setRead({ repos, error: "", isReading: false }),
      (error: unknown) => {
        const words = error instanceof Error ? error.message : String(error);
        if (isCurrent) setRead({ repos: [], error: words, isReading: false });
      },
    );
    return () => {
      isCurrent = false;
    };
  }, [attempt]);
  return { ...read, reread };
}
