// The trading desk's Advanced block (ds5 1): the stats tables (one per book, one per source
// tag), the four `.state` files with Copy, and the two notes the page owes the owner: a halt is
// cleared by hand, and a book goes live only by hand. No button changes a mode or a flag.
import { useMemo } from "react";
import type { AdvancedData } from "../../frame";
import styles from "../desk.module.css";
import { PathRow, whenWords } from "../shared";
import { parseTradingAdvanced } from "./parse";
import type { StatsRow, TradingAdvancedData } from "./parse";
import { byBook, bySource, statsCells } from "./statsTables";
import type { StatsGroup } from "./statsTables";

const HALTED_NOTE =
  "A drawdown halt is the halted flag on the book's row in .state/desk.db: the daemon sets it and only you clear it, with the daemon stopped. No command or route does it yet.";
const LIVE_NOTE =
  "A book goes live only by your own hand: trading-desk golive <book> prints the steps, and this page never changes a book's mode or touches its keys (spec 7.13; the console switch comes in M3).";
const SETTLE_NOTE =
  "Closures settle from Alpaca's fills; entries that never filled aren't counted.";

function StatsTable({ heading, groups }: { heading: string; groups: StatsGroup[] }) {
  return (
    <table className={styles.stats}>
      <thead>
        <tr>
          <th scope="col">{heading}</th>
          <th scope="col">open</th>
          <th scope="col">closed</th>
          <th scope="col">win rate</th>
          <th scope="col">realized total</th>
          <th scope="col">average</th>
        </tr>
      </thead>
      <tbody>
        {groups.map((group) => {
          const cells = statsCells(group);
          return (
            <tr key={group.name}>
              <th scope="row">{group.name}</th>
              <td>{group.open}</td>
              <td>{group.closed}</td>
              <td>{cells.winRate}</td>
              <td>{cells.total}</td>
              <td>{cells.average}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function Stats({ extra }: { extra: TradingAdvancedData }) {
  const rows: StatsRow[] = extra.rows;
  return (
    <section className={styles.block}>
      <h3 className={styles.subhead}>Stats</h3>
      {extra.statsError && (
        <p className={styles.errorWords}>couldn&apos;t read the stats: {extra.statsError}</p>
      )}
      {rows.length === 0 && extra.statsWords && <p className={styles.quiet}>{extra.statsWords}</p>}
      {rows.length > 0 && (
        <>
          <StatsTable heading="book" groups={byBook(rows)} />
          <StatsTable heading="source" groups={bySource(rows)} />
          <p className={styles.quiet}>{SETTLE_NOTE}</p>
        </>
      )}
    </section>
  );
}

/** The block. */
export function TradingAdvanced({ data }: { data: AdvancedData }) {
  const extra = useMemo(() => parseTradingAdvanced(data.extra), [data.extra]);
  return (
    <div className={styles.advanced}>
      {extra && <Stats extra={extra} />}
      <section className={styles.block}>
        <h3 className={styles.subhead}>Files</h3>
        <dl className={styles.facts}>
          {extra?.files.map((file) => (
            <PathRow
              key={file.label}
              label={file.label}
              path={file.path}
              extra={
                file.exists
                  ? [file.label === "Backups" ? "newest backup" : "", whenWords(file.modified)]
                      .filter(Boolean)
                      .join(" ")
                  : "not created yet"
              }
            />
          ))}
        </dl>
      </section>
      <section className={styles.block}>
        <h3 className={styles.subhead}>Halted books</h3>
        <p className={styles.quiet}>{HALTED_NOTE}</p>
      </section>
      <section className={styles.block}>
        <h3 className={styles.subhead}>Going live</h3>
        <p className={styles.quiet}>{LIVE_NOTE}</p>
      </section>
    </div>
  );
}
