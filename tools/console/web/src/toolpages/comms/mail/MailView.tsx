// The mail page's view (ds4 comms spec 1): a summary line, the account and direction filter,
// one row per account (the filter's account only), and the frame's empty words under the rows
// when every shown account is ok and nothing fits (the filter's own sentence when it is set).
import { useEffect, useMemo } from "react";
import type { ListState } from "../../frame";
import { styles, useNow } from "../shared";
import { AccountRow } from "./AccountRow";
import { FilterBar } from "./filter/FilterBar";
import { effectiveFilter, matchesDirection } from "./filter/filterModel";
import { saveMailFilter, useMailFilter } from "./filter/filterStore";
import { emptyWords } from "./filter/filterWords";
import { mailSummary } from "./mailWords";
import { parseMail } from "./parse";

/** The sheet's content. */
export function MailView({ data, state }: { data: unknown; state: ListState }) {
  const view = useMemo(() => parseMail(data), [data]);
  const now = useNow();
  const saved = useMailFilter();
  const filter = effectiveFilter(saved, view.accounts);
  // An account that was removed: forget it, so the activity and the next visit agree.
  useEffect(() => {
    if (filter !== saved) saveMailFilter(filter);
  }, [filter, saved]);
  const accounts =
    filter.account === null
      ? view.accounts
      : view.accounts.filter((a) => a.alias === filter.account);
  const shownCount = accounts.reduce(
    (sum, a) => sum + a.messages.filter((m) => matchesDirection(m, filter.direction)).length,
    0,
  );
  const isQuiet = accounts.every((account) => account.status === "ok") && shownCount === 0;
  const isUnfiltered = filter.account === null && filter.direction === "both";
  return (
    <div className={styles.view}>
      <p className={styles.summary}>{mailSummary(view)}</p>
      <FilterBar accounts={view.accounts} filter={filter} onChange={saveMailFilter} />
      <ul className={styles.rows}>
        {accounts.map((account) => (
          <AccountRow
            key={account.alias}
            account={account}
            now={now}
            direction={filter.direction}
          />
        ))}
      </ul>
      {isQuiet &&
        (isUnfiltered ? state.empty : <p className={styles.quiet}>{emptyWords(filter)}</p>)}
    </div>
  );
}
