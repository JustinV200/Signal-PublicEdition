// The trading desk's view (ds5 1): the summary line with Pause all, then every book. With the
// daemon down it shows the frame's error block with the check's words and fix, then the books
// from the config (no numbers, no buttons). No books reads the frame's empty words.
import { useMemo, useState } from "react";
import { partError, postToolAction } from "../../../api";
import { Button, Mark } from "../../../ui";
import { ListStateBlock } from "../../frame";
import type { ListState } from "../../frame";
import styles from "../desk.module.css";
import { BookRow, PAUSE_PATH } from "./BookRow";
import { parseTradingView } from "./parse";
import { allPausedOrHalted, summaryParts } from "./tradingWords";

/** The Pause all / Resume all button's state: what it asks, and why a try failed. */
function usePauseAll(refresh: () => void, isResume: boolean) {
  const [isPending, setIsPending] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const run = async () => {
    setIsPending(true);
    setFailure(null);
    try {
      await postToolAction(PAUSE_PATH, { book: null, paused: !isResume });
      refresh();
    } catch (error) {
      setFailure(partError(error instanceof Error ? error.message : String(error)).error);
    } finally {
      setIsPending(false);
    }
  };
  return { isPending, failure, run };
}

/** The trading sheet's content. */
export function BooksView({ data, state }: { data: unknown; state: ListState }) {
  const view = useMemo(() => parseTradingView(data), [data]);
  const isResume = view ? allPausedOrHalted(view.books) : false;
  const pauseAll = usePauseAll(state.refresh, isResume);
  if (!view) return state.empty;
  const isDown = view.source === "config";
  if (view.books.length === 0 && !isDown) return state.empty;
  const parts = summaryParts(view);
  return (
    <div className={styles.view}>
      {isDown && (
        <ListStateBlock
          kind="error"
          name="Trading desk"
          error={partError(view.check.words, view.check.fix ?? "", view.check.command ?? "")}
          onCheckAgain={state.refresh}
        />
      )}
      <div className={styles.summary}>
        <p>
          <span>{parts.main}</span>
          {parts.stale && (
            <span>
              {" "}
              · <Mark shape="half" /> {parts.stale}
            </span>
          )}
        </p>
        {!isDown && (
          <Button pending={pauseAll.isPending} onClick={() => void pauseAll.run()}>
            {isResume ? "Resume all" : "Pause all"}
          </Button>
        )}
      </div>
      {parts.usageOut && (
        <p className={styles.line2}>
          <span>
            <Mark shape="square" /> {parts.usageOut}
          </span>
        </p>
      )}
      {pauseAll.failure && <p className={styles.errorWords}>failed: {pauseAll.failure}</p>}
      {view.daemonError && (
        <p className={styles.line2}>
          <span>
            <Mark shape="half" /> couldn&apos;t read the live numbers: {view.daemonError}
          </span>
        </p>
      )}
      <ul className={styles.rows}>
        {view.books.map((book) => (
          <BookRow key={book.name} book={book} source={view.source} state={state} />
        ))}
      </ul>
    </div>
  );
}
