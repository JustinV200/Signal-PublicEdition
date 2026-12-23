// Long lists show a first few rows, then `Show 20 more` (frame list conventions, ds5 6).
import { useState } from "react";
import type { ReactNode } from "react";
import { Button } from "../../../ui";

/** Rows each `Show 20 more` adds. */
const STEP = 20;

/**
 * How many of `total` rows to show and the button that shows more (null when all show).
 *
 * @param total How many rows there are.
 * @param first How many show at first.
 */
export function useShowMore(total: number, first: number): { shown: number; button: ReactNode } {
  const [shown, setShown] = useState(first);
  const button =
    total > shown ? (
      <p>
        <Button onClick={() => setShown((count) => count + STEP)}>Show {STEP} more</Button>
      </p>
    ) : null;
  return { shown, button };
}
