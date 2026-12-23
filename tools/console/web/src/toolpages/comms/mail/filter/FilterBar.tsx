// The mail page's filter bar: an Account and a Direction select (shared Select, each option with its
// count under the other filter) and the line saying what is shown. Like the Scheduler's list
// filters; no state of its own.
import { useId } from "react";
import { Select } from "../../../../ui";
import type { MailAccount } from "../parse";
import type { Direction, MailFilter } from "./filterModel";
import { accountOptions, directionOptions, filterWords } from "./filterWords";
import styles from "../mail.module.css";

interface FilterBarProps {
  accounts: readonly MailAccount[];
  filter: MailFilter;
  onChange: (filter: MailFilter) => void;
}

/** The two selects and the `Showing ...` line. */
export function FilterBar({ accounts, filter, onChange }: FilterBarProps) {
  const accountId = useId();
  const directionId = useId();
  return (
    <div className={styles.filterBar}>
      <label className={styles.pick}>
        <span>Account</span>
        <Select
          id={accountId}
          aria-label="Account"
          options={accountOptions(accounts, filter.direction)}
          value={filter.account ?? ""}
          onChange={(value) => onChange({ ...filter, account: value || null })}
        />
      </label>
      <label className={styles.pick}>
        <span>Direction</span>
        <Select
          id={directionId}
          aria-label="Direction"
          options={directionOptions(accounts, filter.account)}
          value={filter.direction}
          onChange={(value) => onChange({ ...filter, direction: value as Direction })}
        />
      </label>
      <p className={styles.filterWords} aria-live="polite">
        Showing {filterWords(filter)}
      </p>
    </div>
  );
}
