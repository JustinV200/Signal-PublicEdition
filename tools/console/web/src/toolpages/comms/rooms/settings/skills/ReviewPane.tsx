// Everything a room skill hands the agent, and the Approve under it. The digest sent is the one
// of the review drawn here; a new review starts unread again.
import { useEffect, useState } from "react";
import { approveRoomSkill } from "../../../../../api/rooms";
import type { RoomSkillReview } from "../../../../../api/rooms";
import { ActionLine, look, refreshRoom, useRoomAction } from "../../../../../rooms";
import {
  approveOff,
  binaryCount,
  CutName,
  drawNext,
  filesWords,
  notShownCount,
  ReviewBody,
  shortHash,
  useAsked,
  useReading,
  warningCount,
  warningsWords,
} from "../../../../../skills";
import type { Reading } from "../../../../../skills";
import { Button, CopyButton, Mark } from "../../../../../ui";
import type { Known } from "../form";
import { approveBlock, SETTLE_MS } from "./approveBlock";
import { runsWithWords } from "./skillWords";
import styles from "./skills.module.css";

export interface ReviewPaneProps {
  room: string;
  review: RoomSkillReview;
  /** The digest in a fresh list of the room's skills; null when there is none to compare. */
  listedDigest: string | null;
  fullAuto: Known<boolean>;
  changed: string[] | null;
  blockedWhy: string | null;
  onReadAgain(): void;
  /** The server has another skill than the one approved; `body` may carry its review. */
  onRefused(body: unknown): void;
  onApproved(): void;
}

/** True once `reading` has been on screen for a moment. */
function useSettled(reading: Reading | "failed" | null): boolean {
  const [settled, setSettled] = useState<Reading | "failed" | null>(null);
  useEffect(() => {
    if (reading === null) return;
    const timer = setTimeout(() => setSettled(reading), SETTLE_MS);
    return () => clearTimeout(timer);
  }, [reading]);
  return reading !== null && settled === reading;
}

function Facts({ review, fullAuto }: Pick<ReviewPaneProps, "review" | "fullAuto">) {
  return (
    <dl className={look.facts}>
      <dt>Skill</dt>
      <dd>
        <CutName text={review.name} blank="(no name given)" />
      </dd>
      <dt>From</dt>
      <dd>this room</dd>
      <dt>Files</dt>
      <dd>{filesWords(review)}</dd>
      <dt>Snapshot</dt>
      <dd>
        {review.digest ? (
          <>
            <code title={review.digest}>{shortHash(review.digest)}…</code>
            <CopyButton text={review.digest} />
          </>
        ) : (
          "not complete"
        )}
      </dd>
      <dt>Runs with</dt>
      <dd>{runsWithWords(fullAuto)}</dd>
    </dl>
  );
}

export function ReviewPane(props: ReviewPaneProps) {
  const { room, review, listedDigest, changed, blockedWhy } = props;
  const reading = useReading(review);
  const { asked, ask, askAll } = useAsked(reading);
  const isSettled = useSettled(reading);
  const action = useRoomAction();
  const block = approveBlock(review, reading, asked, isSettled);
  const isStale = listedDigest !== null && review.digest !== "" && listedDigest !== review.digest;
  const read = reading !== null && reading !== "failed" ? reading : null;
  const left = notShownCount(reading, asked);
  const binaries = binaryCount(reading);
  const warnings = warningsWords(warningCount(reading, changed !== null));
  const why = block?.words ?? blockedWhy;

  const approve = async () => {
    if (why || isStale) return;
    const done = await action.run(
      async () => {
        const result = await approveRoomSkill(room, review.name, review.digest);
        const isOld =
          result.kind === "refused" &&
          (result.code === "skill_changed" || result.code === "not_shown");
        if (isOld) props.onRefused(result.body.review);
        return result;
      },
      { lead: "Not approved" },
    );
    refreshRoom(room);
    if (done) props.onApproved();
  };

  return (
    <>
      {changed && (
        <div role="status">
          <p className={look.line}>
            <Mark shape="triangle" /> Changed since you opened it. Nothing was approved.
          </p>
          <ul className={styles.paths}>
            {changed.map((path, index) => (
              <li key={index}>
                <CutName text={path} />
              </li>
            ))}
          </ul>
        </div>
      )}
      <Facts review={review} fullAuto={props.fullAuto} />
      <p className={look.hint}>
        Only the text below is handed to the agent. If it tells the agent to open or run a file in
        the room&apos;s folder, that is the file as it is then, and any member can change it.
      </p>
      <ReviewBody reading={reading} changedPaths={changed ?? []} asked={asked} onAsk={ask} />
      {binaries > 0 && (
        <p className={look.hint}>
          Files that aren&apos;t shown as text are not handed to the agent with this skill. They are
          in the room&apos;s folder, like any file a member adds.
        </p>
      )}
      {read && (
        <div className={look.buttons}>
          <Button
            offReason={left ? undefined : "Everything is shown."}
            onClick={() => left && askAll(drawNext(read, asked))}
          >
            Show the rest
          </Button>
          <span className={look.reason} role="status">
            {left ? "" : "Everything is shown."}
          </span>
        </div>
      )}
      {warnings && <p className={look.line}>{warnings}</p>}
      {isStale ? (
        <p className={look.line} role="status">
          This skill changed. Look again.
          <Button onClick={props.onReadAgain}>Read it again</Button>
        </p>
      ) : block?.isFinal ? (
        <p className={look.line} role="status">
          <Mark shape="cross" /> {block.words}
        </p>
      ) : (
        <div className={look.buttons}>
          <Button
            primary
            offReason={why ?? undefined}
            pending={action.isPending}
            onClick={() => void approve()}
          >
            Approve
          </Button>
          {why && why !== approveOff(null) && <span className={look.reason}>{why}</span>}
        </div>
      )}
      <ActionLine action={action} usesDialog />
    </>
  );
}
