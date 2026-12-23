// The Advanced stats tables, pure: one table per book and one per source tag. Win rate and the
// money columns read `n/a` until a closed trade is scored; the rows come as integer cents.
import { signedMoney } from "../shared";
import type { StatsRow } from "./parse";

const NOT_SCORED = "n/a";
const CENTS = 100;
const PERCENT = 100;

/** One table row: the group's name and its summed counts. */
export interface StatsGroup {
  name: string;
  open: number;
  closed: number;
  scored: number;
  wins: number;
  pnlCents: number;
}

function sumBy(rows: readonly StatsRow[], key: (row: StatsRow) => string): StatsGroup[] {
  const groups = new Map<string, StatsGroup>();
  for (const row of rows) {
    const name = key(row);
    const group = groups.get(name) ?? { name, open: 0, closed: 0, scored: 0, wins: 0, pnlCents: 0 };
    group.open += row.open;
    group.closed += row.closed;
    group.scored += row.scored;
    group.wins += row.wins;
    group.pnlCents += row.pnlCents;
    groups.set(name, group);
  }
  return [...groups.values()];
}

/** One group per book, in first-seen order. */
export const byBook = (rows: readonly StatsRow[]): StatsGroup[] => sumBy(rows, (row) => row.book);

/** One group per source tag, in first-seen order. */
export const bySource = (rows: readonly StatsRow[]): StatsGroup[] =>
  sumBy(rows, (row) => row.source);

/** The three computed cells of a group: win rate, realized total and per-trade average. */
export function statsCells(group: StatsGroup): { winRate: string; total: string; average: string } {
  if (group.scored === 0) return { winRate: NOT_SCORED, total: NOT_SCORED, average: NOT_SCORED };
  return {
    winRate: `${Math.round((group.wins / group.scored) * PERCENT)}% of ${group.scored}`,
    total: signedMoney(group.pnlCents / CENTS),
    average: signedMoney(Math.round(group.pnlCents / group.scored) / CENTS),
  };
}
