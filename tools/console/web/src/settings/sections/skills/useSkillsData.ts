// Reads the skill catalog and the waiting imports for Settings > Skills (ds2 2): both on
// mount and on `reload`, the waiting imports alone on `reloadPending`. A failed read keeps
// the last good lists and says why; a reply that arrives late (after unmount, or after a
// newer read) is ignored.
import { useCallback, useEffect, useRef, useState } from "react";
import { getPending, getSkills } from "../../../api";
import type { CatalogSkill, PendingImport } from "../../../api";

export interface SkillsData {
  catalog: CatalogSkill[] | null;
  pending: PendingImport[] | null;
  isLoading: boolean;
  /** The server's words when the last read failed; null otherwise. */
  error: string | null;
  reload: () => void;
  reloadPending: () => void;
}

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}

/** The Skills section's two lists and how to re-read them. */
export function useSkillsData(): SkillsData {
  const [catalog, setCatalog] = useState<CatalogSkill[] | null>(null);
  const [pending, setPending] = useState<PendingImport[] | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const latest = useRef(0);

  const read = useCallback(async (isCatalogToo: boolean) => {
    const mine = ++latest.current;
    try {
      const [skills, waiting] = await Promise.all([
        isCatalogToo ? getSkills() : Promise.resolve(null),
        getPending(),
      ]);
      if (mine !== latest.current) return;
      if (skills) setCatalog(skills);
      setPending(waiting);
      setError(null);
    } catch (failure) {
      if (mine === latest.current) setError(messageOf(failure));
    } finally {
      if (mine === latest.current) setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    // Its setState calls come after the awaited reads, never synchronously.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void read(true);
    // Unmount: a reply still on its way must not set state.
    return () => {
      latest.current += 1;
    };
  }, [read]);

  // The first read starts with isLoading already true, so only a re-read sets it.
  const reload = useCallback(() => {
    setIsLoading(true);
    void read(true);
  }, [read]);
  const reloadPending = useCallback(() => {
    setIsLoading(true);
    void read(false);
  }, [read]);
  return { catalog, pending, isLoading, error, reload, reloadPending };
}
