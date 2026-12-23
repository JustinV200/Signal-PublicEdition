// The "changed outside this page" banner: shown when the file holds changes the tool hasn't been
// allowed to use (it keeps the last allowed rules meanwhile), or when the record of allowed rules
// can't be read. Each held change says in words whether it lets the browser do more. The two
// buttons only propose: Review and allow sends the file's rules (the dialog shows them),
// Put back sends the allowed ones (stricter, no dialog).
import { Button, Mark } from "../../../../ui";
import type { RulesRead } from "./model/rulesModel";
import styles from "./rules.module.css";

const UNREADABLE_WORDS =
  "The record of your allowed rules can't be read, so the browser uses the strictest rules plus anything stricter in the file.";

interface PendingBannerProps {
  read: RulesRead;
  /** Why the buttons are off (unsaved edits, reading, a save waiting); undefined when on. */
  lockReason?: string;
  onReview: () => void;
  onPutBack: () => void;
}

/** The banner; null when nothing is held back. */
export function PendingBanner({ read, lockReason, onReview, onPutBack }: PendingBannerProps) {
  const isUnreadable = read.approval === "unreadable";
  if (read.pending.length === 0 && !isUnreadable) return null;
  const intro = isUnreadable
    ? UNREADABLE_WORDS
    : `${read.file} was changed outside this page in ways that let the browser do more. The browser ignores those changes and keeps your last allowed rules until you allow them.`;
  return (
    <section className={styles.banner} aria-label="Changes waiting for your Allow">
      <p className={styles.bannerHead}>
        <Mark shape="triangle" /> {intro}
      </p>
      <ul className={styles.plainList}>
        {read.pending.map((change) => (
          <li key={change.words}>
            <strong>{change.isLooser ? "Lets it do more:" : "Stricter:"}</strong> {change.words}
          </li>
        ))}
      </ul>
      {read.fileRules && read.pending.length > 0 && (
        <span className={styles.buttons}>
          <Button quietReason={lockReason} onClick={onReview}>
            Review and allow
          </Button>
          <Button quietReason={lockReason} onClick={onPutBack}>
            Put back the allowed rules
          </Button>
        </span>
      )}
    </section>
  );
}
