// The review screen (ds2 3.2): the facts, the notices, the whole skill file by file, and the
// Approve bar. It shows a snapshot; Approve installs exactly this. If the files change first,
// the server sends a fresh review, which replaces this one under a banner naming what changed.
// `ReviewScreen` holds the state; `ReviewPage` draws it, and never reads a file's text.
import { useLayoutEffect } from "react";
import type { Review } from "../../api";
import { Button } from "../../ui";
import { ApproveBar } from "./ApproveBar";
import { ChangedNotice } from "./Notices";
import type { Reading } from "./reading/readReview";
import { useAsked } from "./reading/useAsked";
import { useReading } from "./reading/useReading";
import { ReviewBody } from "./ReviewBody";
import { ReviewFacts } from "./ReviewFacts";
import { approveLabel, approveOff } from "./reviewModel";
import type { ApproveView, Asked } from "./reviewModel";
import { useApprove } from "./useApprove";
import { binaryCount, binaryWords, notShownCount, notShownWords, warningCount } from "./warnings";
import styles from "./review.module.css";

const APPROVE_PROMISE =
  "Approve installs exactly this; if a file changes first, the review comes back.";
const SNAPSHOT_WORDS = `Everything below is the whole skill as it was when this review opened. ${APPROVE_PROMISE}`;

/** The line over the files. It says "the whole skill" only when all of it is on the page. */
function snapshotWords(notShown: number, binary: number): string {
  const missing = [notShownWords(notShown), binaryWords(binary)].filter(Boolean).join(", and ");
  if (!missing) return SNAPSHOT_WORDS;
  return `This is the skill as it was when this review opened, but ${missing}. ${APPROVE_PROMISE}`;
}

const INCOMPLETE_WORDS = "Not everything could be read, so what is below isn't the whole skill.";

interface ReviewScreenProps {
  review: Review;
  /** The import was renamed in this session (the Approve label says so). */
  isRenamed: boolean;
  onBack: () => void;
  onRemove: (name: string) => void;
  /** The installed line has shown; the list comes back. */
  onInstalled: () => void;
}

interface ReviewPageProps {
  view: ApproveView;
  /** Null while the files are still being read; they show, and Approve can work, after that. */
  reading: Reading | "failed" | null;
  isRenamed: boolean;
  /** What each file's block has been asked for, by row. */
  asked?: ReadonlyMap<number, Asked>;
  onAsk?: (index: number, next: Asked) => void;
  onApprove: () => void;
  onRead: () => void;
  onBack: () => void;
  onRemove: (name: string) => void;
}

/** The page for one state of a review. */
export function ReviewPage(props: ReviewPageProps) {
  const { view, reading, isRenamed, asked = new Map<number, Asked>(), onBack, onRemove } = props;
  const shown = view.review;
  const notShown = notShownCount(reading, asked);
  const binary = binaryCount(reading);
  // Nothing is said of the whole until the files are read, and nothing is below after a failure.
  const isRead = reading !== null && reading !== "failed";
  const snapshotNote = isRead ? snapshotWords(notShown, binary) : null;
  const note = shown.digest ? snapshotNote : INCOMPLETE_WORDS;
  return (
    <div className={styles.review}>
      <div>
        <Button onClick={onBack}>‹ Back to skills</Button>
      </div>
      {view.changed && <ChangedNotice paths={view.changed} />}
      <ReviewFacts review={shown} wasDigest={view.wasDigest} />
      {note && <p className={styles.note}>{note}</p>}
      {shown.diffError && <p className={styles.note}>{shown.diffError}</p>}
      <ReviewBody
        reading={reading}
        changedPaths={view.changed ?? []}
        asked={asked}
        onAsk={props.onAsk}
      />
      <ApproveBar
        view={view}
        label={approveLabel(shown, isRenamed)}
        waitReason={approveOff(reading)}
        warnings={warningCount(reading, view.changed !== null)}
        notShown={notShown}
        binary={binary}
        isShown={isRead}
        onApprove={props.onApprove}
        onRead={props.onRead}
        onRemove={() => onRemove(shown.name)}
        onBack={onBack}
      />
    </div>
  );
}

/** The review of one waiting import. */
export function ReviewScreen({ review, onInstalled, ...rest }: ReviewScreenProps) {
  const { view, approve, read, drawn } = useApprove(review, onInstalled);
  const reading = useReading(view.review);
  const { asked, ask } = useAsked(reading);
  // The files are on screen with this render: the moment before Approve starts now.
  useLayoutEffect(() => {
    if (reading !== null) drawn();
  }, [reading, drawn]);
  return (
    <ReviewPage
      {...rest}
      view={view}
      reading={reading}
      asked={asked}
      onAsk={ask}
      onApprove={() => void approve()}
      onRead={read}
    />
  );
}
