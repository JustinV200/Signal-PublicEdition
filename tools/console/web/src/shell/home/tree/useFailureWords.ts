// A failed tree request (Pin, Close, Mark all read) as words for the line under its control. A
// 401 also signs the page out, as every other request does.
import { useCallback } from "react";
import { UnauthorizedError } from "../../../api";
import { useStore } from "../../../state";

/** `wordsOf(error)`: the server's words for a failure; signs out on a 401. */
export function useFailureWords(): (error: unknown) => string {
  const { dispatch } = useStore();
  return useCallback(
    (error) => {
      if (error instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
      return error instanceof Error ? error.message : String(error);
    },
    [dispatch],
  );
}
