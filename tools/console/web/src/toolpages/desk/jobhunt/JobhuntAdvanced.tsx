// The job hunt Advanced block (ds5 2): the throwaway accounts (host, status and when only: the page
// never runs account.ps1 and never reads a password), the files with Copy, the last board scan,
// the emailed count and whether the jobs browser profile is there. Text only.
import { useMemo } from "react";
import type { AdvancedData } from "../../frame";
import styles from "../desk.module.css";
import { PathRow, whenWords } from "../shared";
import { parseJobhuntAdvanced } from "./parse";
import type { JobhuntAdvancedData } from "./parse";

const ACCOUNT_NOTE = "The page never runs account.ps1 and never reads a password.";
const EMAILED_NOTE = "(digests and flags, never twice)";
const PROFILE_PATH = "tools/browser/.profile-jobs";

function Accounts({ extra }: { extra: JobhuntAdvancedData }) {
  return (
    <section className={styles.block}>
      <h3 className={styles.subhead}>Throwaway accounts</h3>
      {extra.accountsError && <p className={styles.errorWords}>{extra.accountsError}</p>}
      {extra.accounts.length === 0 && !extra.accountsError && (
        <p className={styles.quiet}>no throwaway accounts yet</p>
      )}
      <ul className={styles.rows}>
        {extra.accounts.map((account) => (
          <li key={account.host} className={styles.line2}>
            <code>{account.host}</code>
            <span>{account.status}</span>
            {account.updated && <span>{whenWords(account.updated)}</span>}
          </li>
        ))}
      </ul>
      <p className={styles.quiet}>{ACCOUNT_NOTE}</p>
    </section>
  );
}

function Files({ extra }: { extra: JobhuntAdvancedData }) {
  const { applications, paths, lastScan } = extra;
  const scan = lastScan
    ? `${lastScan.at}${lastScan.rows === null ? "" : ` · ${lastScan.rows.toLocaleString("en-US")} rows`}`
    : "no board scan yet";
  return (
    <section className={styles.block}>
      <h3 className={styles.subhead}>Files</h3>
      <dl className={styles.facts}>
        <PathRow
          label="Applications"
          path={applications.path}
          extra={`${applications.rows.toLocaleString("en-US")} rows`}
        />
        <PathRow label="Records" path={paths.records} />
        <PathRow label="Runbook" path={paths.runbook} />
        <PathRow label="Profile" path={paths.profile} />
        <PathRow label="Run logs" path={paths.logs} />
      </dl>
      <p className={styles.quiet}>Last board scan: {scan}</p>
      <p className={styles.quiet}>
        Emailed: {extra.emailed.toLocaleString("en-US")} postings in emailed.txt {EMAILED_NOTE}
      </p>
      <p className={styles.quiet}>
        Browser profile: <code>{PROFILE_PATH}</code>{" "}
        {extra.isJobsProfilePresent ? "present" : "absent"}
      </p>
    </section>
  );
}

/** The block. */
export function JobhuntAdvanced({ data }: { data: AdvancedData }) {
  const extra = useMemo(() => parseJobhuntAdvanced(data.extra), [data.extra]);
  if (!extra) return null;
  return (
    <div className={styles.advanced}>
      <Accounts extra={extra} />
      <Files extra={extra} />
    </div>
  );
}
