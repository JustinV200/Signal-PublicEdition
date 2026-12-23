// The status words after each tool tab's name (`Usage 42%`). An events page's words
// come from the shell's store (free, no poll); a poll page's from the last view data
// the frame holds: the open page's own 10 s poll keeps it fresh, and every other
// shown poll tab is read every 30 s (`?parts=view`), one tool at a time so a slow
// CLI never runs two processes. A tab with no data yet shows its name alone; one whose
// last read failed keeps its words from the last good read, with `?` in front.
import { useEffect, useMemo } from "react";
import { getToolPage, UnauthorizedError } from "../../../api";
import type { AppState } from "../../../state";
import { useStore } from "../../../state";
import { usePageVisible } from "../../../ui";
import { pageFor } from "../..";
import type { AnyToolPage } from "../..";
import { failedRead } from "./mergeRead";
import type { ToolPageSnapshot } from "./mergeRead";
import { applyRead, readSnapshot, useSnapshotVersion } from "./pageStore";

/** How often a tab that isn't the open page reads its view. */
export const TAB_POLL_MS = 30_000;

/** One tool's tab words: "" for none. A failed read never reads as nothing waiting. */
export function tabWordsFor(page: AnyToolPage, snapshot: ToolPageSnapshot, app: AppState): string {
  // The page's own `Data` type is erased in `AnyToolPage`; this is the one place it is read back.
  const words = page.tabWords as (data: unknown) => string;
  if (page.refresh === "events") return words({ app, read: snapshot.view.data });
  if (snapshot.view.data === null) return "";
  const last = words(snapshot.view.data);
  if (!snapshot.view.error || last.startsWith("?")) return last;
  return last ? `? ${last}` : "? couldn't check";
}

/** Reads each tool's view once, one after the other, until `isStopped`. */
async function readViews(
  tools: readonly string[],
  isStopped: () => boolean,
  onSignedOut: () => void,
): Promise<void> {
  for (const tool of tools) {
    if (isStopped()) return;
    try {
      applyRead(tool, await getToolPage(tool, ["view"]), Date.now());
    } catch (failure) {
      if (failure instanceof UnauthorizedError) return onSignedOut();
      const words = failure instanceof Error ? failure.message : String(failure);
      applyRead(tool, failedRead(["view"], words), Date.now());
    }
  }
}

/**
 * Each shown tool tab's status words, by tool id; only non-empty words are in the map.
 *
 * @param tools The tool ids that have a tab, in row order.
 */
export function useToolTabWords(tools: readonly string[]): ReadonlyMap<string, string> {
  const { state, dispatch } = useStore();
  const isVisible = usePageVisible();
  // Re-render whenever any snapshot changes (the value itself isn't read).
  useSnapshotVersion();
  const toolsKey = tools.join("|");
  const openTool = state.view === "tool" ? state.toolPage : null;

  useEffect(() => {
    if (!isVisible) return;
    // The open page polls itself every 10 s.
    const polled = toolsKey
      .split("|")
      .filter((tool) => tool && tool !== openTool && pageFor(tool)?.refresh === "poll");
    if (polled.length === 0) return;
    let isStopped = false;
    const run = () =>
      void readViews(
        polled,
        () => isStopped,
        () => dispatch({ type: "auth", auth: "out" }),
      );
    run();
    const timer = setInterval(run, TAB_POLL_MS);
    return () => {
      isStopped = true;
      clearInterval(timer);
    };
  }, [toolsKey, openTool, isVisible, dispatch]);

  // The words are worked out each render (cheap), then kept as one string, so the map's
  // identity changes only when a word does and the tab row doesn't re-render on every poll.
  const entries = toolsKey.split("|").flatMap((tool): [string, string][] => {
    const page = pageFor(tool);
    const text = page ? tabWordsFor(page, readSnapshot(tool), state) : "";
    return text ? [[tool, text]] : [];
  });
  const wordsKey = JSON.stringify(entries);
  return useMemo(
    () => new Map<string, string>(JSON.parse(wordsKey) as [string, string][]),
    [wordsKey],
  );
}
