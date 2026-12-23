// The daemon's model list for the page: read on opening, again when a source or the local
// address changes, and on "Check again" (which asks the server and the sign-in afresh).
// A failed read keeps the last list beside the error, so an open form stays.
import { useCallback, useEffect, useRef, useState } from "react";
import { getCatalog, UnauthorizedError } from "../../api";
import type { Catalog } from "../../api";
import { useStore } from "../../state";
import { failureWords } from "./useSave";

export interface CatalogState {
  catalog: Catalog | null;
  /** Why the last read failed; with `catalog` null too, it is still being read. */
  error: string | null;
  isChecking: boolean;
  /** Resolves false when the list couldn't be read. */
  reload: (isFresh?: boolean) => Promise<boolean>;
  /** Read again quietly, for a file check that is running. */
  refresh: () => Promise<boolean>;
}

/** `key` names the settings the list depends on. */
export function useCatalog(key: string): CatalogState {
  const { dispatch } = useStore();
  const [read, setRead] = useState<{ catalog: Catalog | null; error: string | null }>({
    catalog: null,
    error: null,
  });
  const [isChecking, setIsChecking] = useState(false);
  const newest = useRef(0);
  // The read a changed address starts must not replace a fresh one with a remembered answer.
  const isFreshOwed = useRef(false);

  const fetchList = useCallback(
    (isFresh: boolean) => {
      const asked = ++newest.current;
      isFreshOwed.current ||= isFresh;
      return getCatalog(isFreshOwed.current).then(
        (catalog) => {
          if (asked === newest.current) {
            isFreshOwed.current = false;
            setRead({ catalog, error: null });
          }
          return true;
        },
        (failure: unknown) => {
          if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
          if (asked === newest.current) {
            const error = failureWords(failure);
            setRead((last) => ({ catalog: last.catalog, error }));
          }
          return false;
        },
      );
    },
    [dispatch],
  );

  useEffect(() => {
    void fetchList(false);
  }, [fetchList, key]);

  const reload = async (isFresh = false) => {
    setIsChecking(true);
    const isRead = await fetchList(isFresh);
    setIsChecking(false);
    return isRead;
  };
  const refresh = useCallback(() => fetchList(false), [fetchList]);
  return { ...read, isChecking, reload, refresh };
}
