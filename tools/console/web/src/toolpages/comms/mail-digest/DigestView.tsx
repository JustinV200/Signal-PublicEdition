// The mail digest page's view (ds4 comms spec 3): the Last run block, then (once a run has left
// state) each account's window and the facts: files needing review, announcements the hub
// couldn't speak and the digest email. Paths and sentences are text, never links or markup.
import { useMemo } from "react";
import { Mark } from "../../../ui";
import type { ListState } from "../../frame";
import { dateKeyOf, FactList, parseLocal, StateTag, styles, useNow, whenShort } from "../shared";
import { LastRunBlock } from "./LastRunBlock";
import { parseDigest } from "./parse";
import type { DigestData } from "./parse";
import digest from "./digest.module.css";

/** `Needs your review`: the count with its mark, what it means, then each path in code. */
function ReviewFact({ paths }: { paths: readonly string[] }) {
  if (paths.length === 0) return <>nothing</>;
  return (
    <>
      <span className={styles.warnline}>
        <Mark shape="diamond" /> {paths.length} {paths.length === 1 ? "file" : "files"}
      </span>
      <span className={styles.quiet}>
        the KB guard couldn&apos;t check an edit; look at git diff life/
      </span>
      {paths.map((path) => (
        <code key={path}>{path}</code>
      ))}
    </>
  );
}

/** `Owed announcements`: each sentence with why it is still owed. */
function OwedFact({ view, now }: { view: DigestData; now: number }) {
  if (view.pending.length === 0) return <>nothing</>;
  return (
    <>
      {view.pending.map((item, index) => (
        <span key={index} className={digest.owed}>
          <span>&ldquo;{item.sentence}&rdquo;</span>
          <span className={styles.quiet}>
            couldn&apos;t be spoken (the hub was down)
            {item.firstSeen ? `, first tried ${whenShort(item.firstSeen, now)}` : ""}; retried next
            run
          </span>
        </span>
      ))}
    </>
  );
}

/** One account's window: current or behind, and how far it is digested. */
function AccountRow({ account, now }: { account: DigestData["accounts"][number]; now: number }) {
  return (
    <li className={styles.row}>
      <div className={styles.line1}>
        <StateTag
          shape={account.isBehind ? "half" : "check"}
          word={account.isBehind ? "behind" : "current"}
          isStrong
        />
        <span>
          <span className={styles.name}>{account.alias}</span>{" "}
          {account.searchedUntil && (
            <span className={styles.quiet}>
              digested through {whenShort(account.searchedUntil, now)}
            </span>
          )}
        </span>
        {account.isBehind && (
          <span className={`${styles.under} ${styles.caption}`}>
            its search failed or hit the cap on the last run; the next run reads from here
          </span>
        )}
      </div>
    </li>
  );
}

/** The sheet's content. */
export function DigestView({ data, state }: { data: unknown; state: ListState }) {
  const view = useMemo(() => parseDigest(data), [data]);
  const now = useNow();
  const email = view.digestEmailAt
    ? `Signal digest ${dateKeyOf(parseLocal(view.digestEmailAt))} · built ${whenShort(view.digestEmailAt, now)}`
    : "none yet";
  return (
    <div className={styles.view}>
      <LastRunBlock view={view} now={now} state={state} />
      {!view.hasState ? (
        state.empty
      ) : (
        <>
          <h3 className={digest.head}>Accounts</h3>
          <ul className={styles.rows}>
            {view.accounts.map((account) => (
              <AccountRow key={account.alias} account={account} now={now} />
            ))}
          </ul>
          <FactList
            facts={[
              { term: "Needs your review", value: <ReviewFact paths={view.needsReview} /> },
              { term: "Owed announcements", value: <OwedFact view={view} now={now} /> },
              { term: "Digest email", value: email },
            ]}
          />
        </>
      )}
    </div>
  );
}
