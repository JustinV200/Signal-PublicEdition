// The repos a `Start a manager` action can name (`GET /api/scheduler/repos`), read once, the
// first time the action is picked (the same read-once pattern as `useSkills`).
import { useEffect, useState } from "react";
import { getRepos } from "../../../../../api/scheduler";
import type { Repo } from "../../../../../api/scheduler";

export interface ReposRead {
  status: "idle" | "reading" | "ready" | "failed";
  repos: Repo[];
  error: string;
}

/** Reads the repos once `isWanted` is true. */
export function useRepos(isWanted: boolean): ReposRead {
  const [read, setRead] = useState<{ repos: Repo[]; error: string; isDone: boolean }>({
    repos: [],
    error: "",
    isDone: false,
  });

  useEffect(() => {
    if (!isWanted || read.isDone) return;
    let isCurrent = true;
    getRepos().then(
      (repos) => isCurrent && setRead({ repos, error: "", isDone: true }),
      (error: unknown) =>
        isCurrent &&
        setRead({
          repos: [],
          error: error instanceof Error ? error.message : String(error),
          isDone: true,
        }),
    );
    return () => {
      isCurrent = false;
    };
  }, [isWanted, read.isDone]);

  if (!read.isDone) return { status: isWanted ? "reading" : "idle", repos: [], error: "" };
  return { status: read.error ? "failed" : "ready", repos: read.repos, error: read.error };
}
