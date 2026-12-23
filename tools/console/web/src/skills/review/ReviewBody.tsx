// What a review holds: SKILL.md's keys, the notices and every file, or why they aren't there.
// Shared by the import review and a room skill's review, so "shows everything" is one thing.
import { FileBlock } from "./FileBlock";
import { Banner, KeyRows } from "./Notices";
import type { Reading } from "./reading/readReview";
import { CHECKING_WORDS, FAILED_WORDS } from "./reviewModel";
import type { Asked } from "./reviewModel";
import styles from "./review.module.css";

export interface ReviewBodyProps {
  /** Null while the files are still being read. */
  reading: Reading | "failed" | null;
  /** The paths that differ from what the user first reviewed. */
  changedPaths: readonly string[];
  /** What each file's block has been asked for, by row. */
  asked?: ReadonlyMap<number, Asked>;
  onAsk?: (index: number, next: Asked) => void;
}

/** The keys, the notices and the files, once read. */
function Files({ reading, changedPaths, asked, onAsk }: ReviewBodyProps & { reading: Reading }) {
  return (
    <>
      <KeyRows keys={reading.keys} />
      {reading.notices.map((words) => (
        <Banner key={words} words={words} />
      ))}
      {/* A block keeps what was asked of it only for the reading it was asked of. */}
      <div className={styles.files}>
        {reading.rows.map((row, index) => (
          <FileBlock
            // The index too: two rows that couldn't be read share a blank path and hash.
            key={`${index}:${row.row.path}:${row.row.file?.sha256 ?? "removed"}`}
            reading={row}
            isChangedSinceReview={changedPaths.includes(row.row.path)}
            asked={asked?.get(index)}
            onAsk={(next) => onAsk?.(index, next)}
          />
        ))}
      </div>
    </>
  );
}

/** What has come of reading the files: still at it, failed, or all of it. */
export function ReviewBody({ reading, ...rest }: ReviewBodyProps) {
  if (reading === "failed") return <Banner words={FAILED_WORDS} />;
  if (reading) return <Files {...rest} reading={reading} />;
  return (
    <p className={styles.note} role="status">
      {CHECKING_WORDS}
    </p>
  );
}
