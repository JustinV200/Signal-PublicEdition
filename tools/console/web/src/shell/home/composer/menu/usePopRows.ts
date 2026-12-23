// How many rows the open list shows (ds2 4.1's fitPop): measured when it opens,
// when its items change and when the window resizes, so a short window gives
// fewer rows (never under 3) and the list never rises past the sheet's head.
import { useLayoutEffect, useState } from "react";
import type { RefObject } from "react";
import { MAX_POP_ROWS, popRows } from "../items/popRows";

interface PopRowsInput {
  open: boolean;
  total: number;
  hasMoreLine: boolean;
  pop: RefObject<HTMLElement | null>;
  list: RefObject<HTMLElement | null>;
  composer: RefObject<HTMLElement | null>;
  /** Anything that changes what the list holds, to re-measure on. */
  deps: unknown;
}

type Refs = Pick<PopRowsInput, "pop" | "list" | "composer">;

/** The measured room for rows and one row's height; null while anything is missing. */
function measure({ pop, list, composer }: Refs): { roomPx: number; rowPx: number } | null {
  const popEl = pop.current;
  const listEl = list.current;
  const boxCell = popEl?.parentElement;
  // Home's sheet's first row is the agent head (Home.tsx); the shell isn't u04's to give it a ref.
  const head = composer.current?.parentElement?.firstElementChild;
  const option = listEl?.querySelector<HTMLElement>("[role=option]");
  if (!popEl || !listEl || !boxCell || !head || !option) return null;
  // Layout values for the pop's own size, so anim-pop's 4px rise doesn't skew the count.
  const popBottom =
    boxCell.getBoundingClientRect().bottom - parseFloat(getComputedStyle(popEl).bottom);
  const moreLine = popEl.querySelector<HTMLElement>("[data-more]");
  const chrome = popEl.offsetHeight - listEl.offsetHeight - (moreLine?.offsetHeight ?? 0);
  const roomPx = popBottom - head.getBoundingClientRect().bottom - chrome;
  return { roomPx, rowPx: option.offsetHeight };
}

/** The row count for the open list; MAX while closed or before it can be measured. */
export function usePopRows(input: PopRowsInput): number {
  const [rows, setRows] = useState(MAX_POP_ROWS);
  const { open, total, hasMoreLine, deps } = input;
  const { pop, list, composer } = input;
  useLayoutEffect(() => {
    if (!open) return;
    const fit = () => {
      const size = measure({ pop, list, composer });
      setRows(size ? popRows({ ...size, total, hasMoreLine }) : MAX_POP_ROWS);
    };
    fit();
    window.addEventListener("resize", fit);
    return () => window.removeEventListener("resize", fit);
  }, [open, total, hasMoreLine, pop, list, composer, deps]);
  return rows;
}
