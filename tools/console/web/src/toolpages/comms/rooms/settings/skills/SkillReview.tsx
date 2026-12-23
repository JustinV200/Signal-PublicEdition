// A room skill's review, in place of the section: the way back, then the review once read.
import { useEffect, useRef } from "react";
import { look } from "../../../../../rooms";
import { Button, Mark } from "../../../../../ui";
import { ReviewPane } from "./ReviewPane";
import type { ReviewPaneProps } from "./ReviewPane";
import { useSkillReview } from "./useSkillReview";

export interface SkillReviewProps extends Pick<
  ReviewPaneProps,
  "room" | "listedDigest" | "fullAuto" | "blockedWhy" | "onApproved"
> {
  name: string;
  onBack(): void;
  /** The list is old: read the room again. */
  onRefresh(): void;
}

export function SkillReview({ name, onBack, onRefresh, ...rest }: SkillReviewProps) {
  const { review, failed, changed, read, refused } = useSkillReview(rest.room, name);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => heading.current?.focus(), []);
  const readAgain = () => {
    onRefresh();
    void read();
  };
  return (
    <div className={look.section}>
      <div>
        <Button onClick={onBack}>‹ Back to room skills</Button>
      </div>
      <h5 ref={heading} tabIndex={-1}>
        Review a room skill
      </h5>
      {failed !== null ? (
        <p className={look.line} role="status">
          ? Couldn&apos;t load this skill: {failed}
          <Button onClick={readAgain}>Check again</Button>
        </p>
      ) : !review ? (
        <p className={look.line} role="status">
          <Mark shape="dashedRing" /> Reading…
        </p>
      ) : (
        <ReviewPane
          {...rest}
          review={review}
          changed={changed}
          onReadAgain={readAgain}
          onRefused={(body) => {
            refused(body);
            onRefresh();
          }}
        />
      )}
    </div>
  );
}
