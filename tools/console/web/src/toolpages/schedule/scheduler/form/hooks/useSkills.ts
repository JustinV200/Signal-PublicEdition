// The skills a `Run a skill` action can name: the valid ones from the console's catalog
// (`GET /api/skills`), read once, the first time the action is picked.
import { useEffect, useState } from "react";
import { getSkills } from "../../../../../api";

export interface SkillsRead {
  status: "idle" | "reading" | "ready" | "failed";
  /** `[name, source]` for each valid skill. */
  skills: ReadonlyArray<readonly [string, string]>;
  error: string;
}

/** Reads the catalog once `isWanted` is true. */
export function useSkills(isWanted: boolean): SkillsRead {
  const [read, setRead] = useState<Omit<SkillsRead, "status"> & { isDone: boolean }>({
    skills: [],
    error: "",
    isDone: false,
  });

  useEffect(() => {
    if (!isWanted || read.isDone) return;
    let isCurrent = true;
    getSkills().then(
      (catalog) =>
        isCurrent &&
        setRead({
          skills: catalog.filter((skill) => skill.valid).map((skill) => [skill.name, skill.source]),
          error: "",
          isDone: true,
        }),
      (error: unknown) =>
        isCurrent &&
        setRead({
          skills: [],
          error: error instanceof Error ? error.message : String(error),
          isDone: true,
        }),
    );
    return () => {
      isCurrent = false;
    };
  }, [isWanted, read.isDone]);

  if (!isWanted && !read.isDone) return { status: "idle", skills: [], error: "" };
  if (!read.isDone) return { status: "reading", skills: [], error: "" };
  return { status: read.error ? "failed" : "ready", skills: read.skills, error: read.error };
}
