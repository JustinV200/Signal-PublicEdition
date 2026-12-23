// The sticky Approve bar (ds2 3.3). The bar itself is only its buttons: Approve on a row of
// its own above Remove and Back. Everything with words (status, what answers a changed
// review, counts, reasons, Remove's question) sits in a box anchored to the bar's top edge and
// growing up over the page, so no change of words ever moves a button. After the files change
// under an Approve, it holds Approve until the owner says they have read the new review.
import { useState } from "react";
import type { KeyboardEvent } from "react";
import { Button, Mark } from "../../ui";
import type { MarkShape } from "../../ui";
import { RemoveQuestion } from "../RemoveQuestion";
import { statusLine } from "./reviewModel";
import type { ApproveView } from "./reviewModel";
import { binaryWords, notShownWords, warningsWords } from "./warnings";
import styles from "./review.module.css";

const WHAT_APPROVE_DOES =
  "Approve opens a dialog on this PC's desktop. Nothing installs until you click Allow there. It installs into your skills folder (~/.claude/skills), never into Signal's own skills, so nothing here is committed or published.";
const UNREAD_WORDS =
  "The files changed since you reviewed. Nothing was installed. Read the new review above.";

interface ApproveBarProps {
  view: ApproveView;
  label: string;
  /** Why Approve has to wait, when it does. */
  waitReason?: string;
  /** How many `!` warnings stand above. */
  warnings: number;
  /** How many files aren't shown, or only partly. */
  notShown: number;
  /** How many files are binary, so can't be shown at all. */
  binary: number;
  /** The review on screen is drawn, so it can have been read. */
  isShown: boolean;
  onApprove: () => void;
  onRead: () => void;
  onRemove: () => void;
  onBack: () => void;
}

/** What each status looks like: its mark, its colour class and whether a screen reader is told at once. */
const LOOKS: Record<"waiting" | "installed" | "failed", { shape: MarkShape; style: string }> = {
  waiting: { shape: "half", style: styles.working },
  installed: { shape: "check", style: styles.ok },
  failed: { shape: "cross", style: styles.failed },
};

function StatusWords({ view }: { view: ApproveView }) {
  const { status } = view;
  if (status.kind === "idle") return null;
  const look = LOOKS[status.kind];
  return (
    <p
      className={`${styles.status} ${look.style} anim-fade`}
      role={status.kind === "failed" ? "alert" : "status"}
    >
      <Mark shape={look.shape} />
      <span>{statusLine(status, view.review)}</span>
    </p>
  );
}

/** The line after a `changed` reply, with the button that answers it at its far end. */
function UnreadLine({ view, isShown, onRead }: ApproveBarProps) {
  if (!view.isUnread) return null;
  // Not before the new files are drawn, nor for the moment after.
  const heldWords = view.isHeld ? "One moment." : undefined;
  const offReason = isShown ? heldWords : "Not drawn yet.";
  return (
    <div className={styles.unread}>
      <p className={`${styles.status} ${styles.failed}`} role="alert">
        <span aria-hidden="true">!</span>
        <span>{UNREAD_WORDS}</span>
      </p>
      <span className={styles.readButton}>
        <Button quietReason={offReason} onClick={onRead}>
          I've read the new review
        </Button>
      </span>
    </div>
  );
}

/** What the owner should know before pressing anything here. */
function BarNotes(props: ApproveBarProps) {
  const { view, waitReason, warnings, notShown, binary } = props;
  const counts = [warningsWords(warnings), notShownWords(notShown), binaryWords(binary)];
  return (
    <>
      <UnreadLine {...props} />
      {counts.filter(Boolean).map((words) => (
        <p key={words} className={styles.working}>
          {words}
        </p>
      ))}
      {view.review.digest !== "" && waitReason && <p className={styles.note}>{waitReason}</p>}
    </>
  );
}

/** Everything the bar says, in the box above it. Remove's question is asked here too. */
function Words(props: ApproveBarProps & { isAsking: boolean; onAnswered: () => void }) {
  const { view, isAsking, onAnswered, onRemove } = props;
  const isComplete = view.review.digest !== "";
  const isInstalled = view.status.kind === "installed";
  const remove = () => {
    onAnswered();
    onRemove();
  };
  return (
    <div className={styles.words}>
      {isAsking && !isInstalled && <RemoveQuestion onYes={remove} onNo={onAnswered} />}
      <StatusWords view={view} />
      {!isInstalled && <BarNotes {...props} />}
      {!isComplete && (
        <p className={`${styles.status} ${styles.failed}`} role="alert">
          <Mark shape="cross" />
          <span>This review isn't complete, so it can't be approved.</span>
        </p>
      )}
      {isComplete && <p className={styles.note}>{WHAT_APPROVE_DOES}</p>}
    </div>
  );
}

/** Why Approve ignores a click right now; said in the box, or gone in a moment. */
function offWords({ view, waitReason }: ApproveBarProps): string | undefined {
  if (waitReason) return waitReason;
  if (view.isUnread) return "Read the new review first.";
  return view.isHeld ? "One moment." : undefined;
}

/** The two rows, kept at their height when a button is gone. */
function Buttons(props: ApproveBarProps & { onAsk: () => void }) {
  const { view, label, onApprove, onAsk, onBack } = props;
  const isInstalled = view.status.kind === "installed";
  return (
    <>
      <div className={styles.slot}>
        {!isInstalled && view.review.digest !== "" && (
          <Button
            primary
            pending={view.status.kind === "waiting"}
            quietReason={offWords(props)}
            onClick={onApprove}
          >
            {label}
          </Button>
        )}
      </div>
      <div className={styles.buttons}>
        {!isInstalled && (
          <>
            <Button onClick={onAsk}>Remove</Button>
            <Button onClick={onBack}>Back</Button>
          </>
        )}
      </div>
    </>
  );
}

/** A held Enter presses once: its repeats must not press what takes the focus next. */
function ignoreRepeats(event: KeyboardEvent) {
  if (event.repeat && event.key === "Enter") event.preventDefault();
}

/**
 * The bar; its buttons go once installed. An incomplete review (no digest) says so in place
 * of Approve.
 */
export function ApproveBar(props: ApproveBarProps) {
  const [isAsking, setIsAsking] = useState(false);
  return (
    <div className={styles.bar} onKeyDown={ignoreRepeats}>
      <Words {...props} isAsking={isAsking} onAnswered={() => setIsAsking(false)} />
      <Buttons {...props} onAsk={() => setIsAsking(true)} />
    </div>
  );
}
