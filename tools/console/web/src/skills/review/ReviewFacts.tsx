// The review's facts (ds2 3.2): name, where it came from, how many files, the snapshot
// (12 characters, the whole hash as tooltip, Copy) and where Approve installs it.
import type { Review } from "../../api";
import { CopyButton } from "../../ui";
import { cutName, filesWords, shortHash } from "./reviewModel";
import styles from "./review.module.css";

/** A name or path, marked and capped; what is left out is said beside it, not inside it. */
export function CutName(props: { text: string; className?: string; blank?: string }) {
  const { text, className, blank } = props;
  const { shown, more } = cutName(text, blank);
  return (
    <>
      <span className={className ?? styles.ordered}>{shown}</span>
      {more && <span className={styles.change}>{more}</span>}
    </>
  );
}

interface ReviewFactsProps {
  review: Review;
  /** The digest before a "changed since review" reply; null before one. */
  wasDigest: string | null;
}

/** The facts list. */
export function ReviewFacts({ review, wasDigest }: ReviewFactsProps) {
  return (
    <dl className={styles.facts}>
      <dt>Name</dt>
      <dd className={styles.name}>
        <CutName text={review.name} blank="(no name given)" />
      </dd>
      <dt>From</dt>
      <dd>
        <CutName text={review.source} className={styles.path} blank="(no source given)" />
      </dd>
      <dt>Files</dt>
      <dd>{filesWords(review)}</dd>
      <dt>Snapshot</dt>
      <dd>
        {/* A blank digest is an incomplete review: there is no snapshot to name. */}
        {review.digest ? (
          <>
            <code title={review.digest}>{shortHash(review.digest)}…</code>
            <CopyButton text={review.digest} />
          </>
        ) : (
          "not complete"
        )}
        {wasDigest && (
          <span className={styles.note}>
            was <code title={wasDigest}>{shortHash(wasDigest)}…</code>
          </span>
        )}
      </dd>
      <dt>Installs into</dt>
      <dd>
        <code>~/.claude/skills/{cutName(review.name).shown}/</code>
      </dd>
    </dl>
  );
}
