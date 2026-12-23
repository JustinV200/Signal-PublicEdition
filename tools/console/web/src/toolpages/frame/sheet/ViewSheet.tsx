// The View sheet (ds3 frame spec 3.4): the one raised block on the page. The frame
// draws the sheet, its h2 and the right-hand words (`updated 10s ago`, or
// `Not updating: <why>` with the half mark while old data stays); the page
// renders only the content. No data and no error yet reads `Reading <name>…`; an
// error with nothing to show reads the error block; otherwise the page's View.
// A View may set the h2's title and name sources it couldn't read through `setSheetHead`.
// An events page's View draws its own loading words from the store, so it always
// renders, with any read error above it.
import type { ComponentType } from "react";
import type { PartState } from "../data/mergeRead";
import { EmptyState } from "../../../empty";
import { Mark } from "../../../ui";
import type { AnyToolPage } from "../..";
import type { ListState, SheetHead } from "../types";
import { ListStateBlock } from "./ListStateBlock";
import styles from "./sheet.module.css";

interface ViewSheetProps {
  page: AnyToolPage;
  tool: string;
  /** The page's data for its View: the provider's JSON, or an events page's store data. */
  data: unknown;
  view: PartState<unknown>;
  /** Epoch ms for `updated Ns ago`. */
  now: number;
  refresh: () => void;
  askMain: (text: string) => void;
  onCheckAgain: () => void;
  /** What the View last said about itself; the frame holds it, as the chat strip reads it too. */
  head: SheetHead | null;
  setSheetHead: (head: SheetHead | null) => void;
}

/** `updated 10s ago`, `updated 4m ago`; "" before the first read. */
function updatedWords(at: number | null, now: number): string {
  if (at === null) return "";
  const seconds = Math.max(0, Math.round((now - at) / 1000));
  if (seconds < 60) return `updated ${seconds}s ago`;
  return `updated ${Math.round(seconds / 60)}m ago`;
}

/** The sheet. */
export function ViewSheet({
  page,
  tool,
  data,
  view,
  now,
  refresh,
  askMain,
  onCheckAgain,
  head,
  setSheetHead,
}: ViewSheetProps) {
  const isStale = view.error !== null && view.data !== null;
  const listState: ListState = {
    tool,
    staleWhy: isStale ? (view.error?.error ?? null) : null,
    empty: <EmptyState label={page.empty.label}>{page.empty.line}</EmptyState>,
    refresh,
    checkAgain: onCheckAgain,
    setSheetHead,
    askMain,
  };
  const View = page.View as ComponentType<{ data: unknown; state: ListState }>;
  const isEvents = page.refresh === "events";
  // An events page's rows keep showing (they come from the store), so a failed read means they
  // aren't fully updating, even before a first good read.
  const isNotUpdating = isStale || (isEvents && view.error !== null);
  let content;
  if (!isEvents && view.data === null) {
    content = view.error ? (
      <ListStateBlock
        kind="error"
        name={page.name}
        error={view.error}
        onCheckAgain={onCheckAgain}
      />
    ) : (
      <ListStateBlock kind="loading" name={page.name} />
    );
  } else {
    content = (
      <>
        {isEvents && view.error && (
          <ListStateBlock
            kind="error"
            name={page.name}
            error={view.error}
            onCheckAgain={onCheckAgain}
          />
        )}
        <View data={data} state={listState} />
      </>
    );
  }
  return (
    <section className={styles.sheet} aria-labelledby="frame-view-h">
      <header className={styles.sheetHead}>
        {/* A page's own title (a room's name) can be long: the tooltip holds all of it. */}
        <h2 id="frame-view-h" className={styles.sheetTitle} title={head?.title}>
          {head?.title ?? page.title}
        </h2>
        <span className={styles.sheetWords}>
          {isNotUpdating ? (
            <>
              <Mark shape="half" /> Not updating: {view.error?.error}
            </>
          ) : head?.notUpdating?.length ? (
            <>
              <Mark shape="half" /> Not updating: {head.notUpdating.join(", ")}
            </>
          ) : isEvents ? (
            // An events page has no poll age: its rows arrive as they happen.
            "live"
          ) : (
            updatedWords(view.at, now)
          )}
        </span>
      </header>
      {content}
    </section>
  );
}
