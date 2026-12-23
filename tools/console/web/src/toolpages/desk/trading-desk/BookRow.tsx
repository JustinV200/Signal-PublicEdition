// One book on the trading page (ds5 1): the state tag, name, mode and preset with the money on
// the right; a second line of facts and any error; the positions; and Pause or Resume. A book
// from the config (daemon down) has no numbers and no buttons. All daemon text is text.
import { useState } from "react";
import { partError, postToolAction } from "../../../api";
import { formatClock } from "../../../time";
import { Button, Mark } from "../../../ui";
import type { ListState } from "../../frame";
import styles from "../desk.module.css";
import { money, signedMoneyText, StateTag } from "../shared";
import type { Book, Position, TradingView } from "./parse";
import { ReasoningFold } from "./ReasoningFold";
import { bookFigures, bookStateLook } from "./tradingWords";

/** The trading desk's pause route. */
export const PAUSE_PATH = "/api/tools/trading-desk/pause";
const PAUSE_NOTE = "paused in the running daemon only: a restart unpauses";
const HALT_NOTE = "halted by its drawdown limit: stays halted until you clear it";

/** One position's line: `qty 10 · entry 189.20 · now 191.05 · +$18.50 · stop 185.00 · ...`. */
function positionWords(position: Position): string {
  if (position.stop === null) return "no thesis: hand-made or adopted position";
  const parts = [
    `qty ${position.qty ?? "?"}`,
    `entry ${position.entry ?? "?"}`,
    `now ${position.now ?? "?"}`,
    signedMoneyText(position.unrealizedPl),
    `stop ${position.stop}`,
    `target ${position.target ?? "none"}`,
    `usage‑out ${position.usageOut ?? "none"}`,
  ];
  return parts.join(" · ");
}

function Positions({ book }: { book: Book }) {
  if (book.positions.length === 0) return <p className={styles.quiet}>no open positions</p>;
  return (
    <ul className={styles.positions}>
      {book.positions.map((position, index) => (
        <li key={`${position.symbol}-${index}`}>
          <span className={styles.symbol}>{position.symbol}</span>
          <span className={styles.figure}>{positionWords(position)}</span>
          {position.reasoning && (
            <ReasoningFold position={position} reasoning={position.reasoning} book={book} />
          )}
        </li>
      ))}
    </ul>
  );
}

function BookFacts({ book }: { book: Book }) {
  return (
    <p className={styles.line2}>
      {book.lastCycle && <span>last cycle {formatClock(book.lastCycle)}</span>}
      {book.lastTrigger && (
        <span>
          trigger <code>{book.lastTrigger}</code>
        </span>
      )}
      {book.buyingPower && <span>buying power {money(book.buyingPower)}</span>}
      {(book.error ?? book.lastError) && (
        <span className={styles.errorWords}>
          <Mark shape="cross" /> {book.error ?? book.lastError}
        </span>
      )}
    </p>
  );
}

/** The row for `book`; `source` says whether its numbers are live. */
export function BookRow({
  book,
  source,
  state,
}: {
  book: Book;
  source: TradingView["source"];
  state: ListState;
}) {
  const [isPending, setIsPending] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const look = bookStateLook(book, source);
  const isLive = source === "daemon";

  const toggle = async () => {
    setIsPending(true);
    setFailure(null);
    try {
      await postToolAction(PAUSE_PATH, { book: book.name, paused: !book.isPaused });
      state.refresh();
    } catch (error) {
      setFailure(partError(error instanceof Error ? error.message : String(error)).error);
    } finally {
      setIsPending(false);
    }
  };

  return (
    <li className={styles.row}>
      <div className={styles.line1}>
        <StateTag shape={look.shape} word={look.word} />
        <span className={styles.name}>
          <strong>{book.name}</strong> <span className={styles.mode}>{book.mode}</span>
          <span className={styles.quiet}> · {book.preset}</span>
        </span>
        <span className={styles.figure}>
          {isLive
            ? bookFigures(book)
            : `pot ${money(book.pot)} · set aside ${money(book.setAside)}`}
        </span>
        {isLive ? (
          <div className={styles.rowBody}>
            <BookFacts book={book} />
            {book.error === null && <Positions book={book} />}
            <div className={styles.acts}>
              {book.isHalted ? (
                <span className={styles.quiet}>{HALT_NOTE}</span>
              ) : (
                <Button pending={isPending} onClick={() => void toggle()}>
                  {book.isPaused ? "Resume" : "Pause"}
                </Button>
              )}
              {book.isPaused && !book.isHalted && (
                <span className={styles.quiet}>{PAUSE_NOTE}</span>
              )}
            </div>
            {failure && <p className={styles.errorWords}>failed: {failure}</p>}
          </div>
        ) : (
          <p className={`${styles.rowBody} ${styles.quiet}`}>no live numbers: the daemon is down</p>
        )}
      </div>
    </li>
  );
}
