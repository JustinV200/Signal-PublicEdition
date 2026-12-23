// One application on the job hunt page (ds5 2): the status tag, company, title and day, then the
// skip reason, location, ATS, the posting link and the notes. Every string is text. The one link
// is the posting, and only when its address starts http(s) (checked here again, not just by the
// server). A flagged row (a reference company, emailed to you) gets a `!` and a --warn rule.
import styles from "../desk.module.css";
import { StateTag } from "../shared";
import { appKind, appLook, dayWords, skipReason } from "./jobhuntWords";
import own from "./jobhunt.module.css";
import type { Application } from "./parse";

const WEB_LINK = /^https?:\/\//i;

/** The row; `today` is `YYYY-MM-DD` (for the day words). */
export function ApplicationRow({ row, today }: { row: Application; today: string }) {
  const look = appLook(row.status);
  const reason = skipReason(row.status);
  const isFlagged = appKind(row.status) === "flagged";
  const link = row.url !== null && WEB_LINK.test(row.url) ? row.url : null;
  return (
    <li className={isFlagged ? `${styles.row} ${own.needsYou}` : styles.row}>
      <div className={styles.line1}>
        <StateTag shape={look.shape} word={look.word} />
        <span className={styles.name}>
          {isFlagged && <span className={own.bang}>! </span>}
          <strong>{row.company}</strong>
          <span className={styles.quiet}> · {row.title}</span>
        </span>
        <span className={styles.figure}>{dayWords(row.date, today)}</span>
        <div className={styles.rowBody}>
          <p className={styles.line2}>
            {reason && <strong>{reason}</strong>}
            {row.location && <span>{row.location}</span>}
            {row.ats && (
              <span>
                <code>{row.ats}</code>
              </span>
            )}
            {link && (
              <a
                className={own.posting}
                href={link}
                target="_blank"
                rel="noopener noreferrer"
                title={link}
              >
                open posting
              </a>
            )}
            {row.notes && (
              <span className={own.notes} title={row.notes}>
                {row.notes}
              </span>
            )}
          </p>
        </div>
      </div>
    </li>
  );
}
