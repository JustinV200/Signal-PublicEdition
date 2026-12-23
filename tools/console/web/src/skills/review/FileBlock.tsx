// One file of the review (ds2 3.2): its whole text as plain text (never markdown, never
// HTML, never a link), with every hidden character marked, or one line in words for a file that
// isn't shown or a removed path. A file past the page's first-view budget is closed until asked
// for. It draws from the review's reading and what has been asked of it, which the page holds,
// and reads the text only on a click. A block's buttons sit in the body, not the summary,
// because a click on a button inside a summary also toggles the block.
import { Button, formatSize } from "../../ui";
import { useLatest } from "./code/useLatest";
import { CodeLines } from "./code/CodeLines";
import { drawMore, startDrawing } from "./code/codeText";
import type { Drawn } from "./code/codeText";
import type { RowReading } from "./reading/readReview";
import { CutName } from "./ReviewFacts";
import { drawnFor, pathWords, shortHash, textFor } from "./reviewModel";
import type { Asked } from "./reviewModel";
import { rowWarnings } from "./warnings";
import styles from "./review.module.css";

interface FileBlockProps {
  reading: RowReading;
  /** The file's content differs from what the user first reviewed. */
  isChangedSinceReview: boolean;
  /** What has been asked of the file's block; nothing when absent. */
  asked?: Asked;
  onAsk?: (next: Asked) => void;
}

/** A row's `!` lines, outside the path's own box. */
function Warnings({ reading }: { reading: RowReading }) {
  return rowWarnings(reading).map((words) => (
    <span key={words} className={styles.change}>
      {words}
    </span>
  ));
}

function Summary({ reading, isChangedSinceReview }: FileBlockProps) {
  const { row } = reading;
  const { file } = row;
  return (
    <>
      <CutName text={row.path} className={styles.path} />
      {file && !file.binary && <span className={styles.size}>{formatSize(file.size)}</span>}
      <Warnings reading={reading} />
      {row.change && <span className={styles.change}>{row.change}</span>}
      {isChangedSinceReview && <span className={styles.change}>changed since review</span>}
    </>
  );
}

function BinaryBlock({ reading, isChangedSinceReview }: FileBlockProps) {
  const { row } = reading;
  const file = row.file;
  if (!file) return null;
  return (
    <details className={styles.file}>
      <summary className={styles.summary}>
        <CutName text={row.path} className={styles.path} />
        <span className={styles.size}>
          {file.note ?? "binary, not shown"} · {formatSize(file.size)} ·{" "}
          {file.sha256 ? (
            <>
              sha256 <code title={file.sha256}>{shortHash(file.sha256)}…</code>
            </>
          ) : (
            "no hash"
          )}
        </span>
        <Warnings reading={reading} />
        {row.change && <span className={styles.change}>{row.change}</span>}
        {isChangedSinceReview && <span className={styles.change}>changed since review</span>}
      </summary>
    </details>
  );
}

/** A file the page's budget didn't reach: its facts, and a button that draws it. */
function ClosedBlock(props: FileBlockProps & { onShow: () => void }) {
  const { reading, onShow } = props;
  return (
    <div className={styles.file}>
      <div className={`${styles.summary} ${styles.static}`}>
        <Summary {...props} />
        <span className={styles.size}>Not shown yet</span>
        <Button onClick={onShow} ariaLabel={`Show ${pathWords(reading.row.path)}`}>
          Show
        </Button>
      </div>
    </div>
  );
}

function TextBlock(props: FileBlockProps) {
  const { reading, asked = { isWhole: false }, onAsk } = props;
  const { row, hasDiff } = reading;
  const { view, drawn } = drawnFor(reading, asked);
  const keep = (next: Asked) => onAsk?.(next);
  const draw = (next: Drawn) => keep({ ...asked, [view]: next });
  const show = () => draw(startDrawing(textFor(reading, view)));
  // The same function on every render, so the drawn lines aren't redrawn for another file.
  const more = useLatest(() => {
    if (drawn) draw(drawMore(textFor(reading, view), drawn));
  });
  if (!drawn) return <ClosedBlock {...props} onShow={show} />;
  const other = view === "diff" ? "whole" : "diff";
  const toggle = () => {
    const next = { ...asked, isWhole: other === "whole" };
    if (!drawnFor(reading, next).drawn) next[other] = startDrawing(textFor(reading, other));
    keep(next);
  };
  return (
    <details className={styles.file} open>
      <summary className={styles.summary}>
        <Summary {...props} />
      </summary>
      <div className={styles.fileButtons}>
        {row.diffNote && <span className={styles.size}>{row.diffNote}</span>}
        {hasDiff && (
          <Button onClick={toggle}>{view === "diff" ? "Show whole file" : "Show the diff"}</Button>
        )}
      </div>
      <CodeLines drawn={drawn} onMore={more} />
    </details>
  );
}

/** A file's block; the kind of file picks the look. */
export function FileBlock(props: FileBlockProps) {
  const { row } = props.reading;
  if (row.change === "removed" || !row.file) {
    return (
      <div className={styles.file}>
        <div className={`${styles.summary} ${styles.static}`}>
          <Summary {...props} />
        </div>
      </div>
    );
  }
  return row.file.binary ? <BinaryBlock {...props} /> : <TextBlock {...props} />;
}
