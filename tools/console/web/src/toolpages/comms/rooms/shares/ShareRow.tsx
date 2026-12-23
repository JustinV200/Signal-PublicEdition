// One waiting file: where it comes from, who asked, and the two answers. Every name in it is
// someone else's words, so each is its own safe text element.
import { useState } from "react";
import { reviewShare } from "../../../../api/rooms";
import type { ShareReview, ShareWhy, WaitingShare } from "../../../../api/rooms";
import { look, plainName, saidWhen, useRoomAction, ActionLine } from "../../../../rooms";
import type { RoomAction } from "../../../../rooms";
import { Button, formatSize, visiblePath } from "../../../../ui";
import { WAITING_WHY } from "./named";
import { ShareLook } from "./ShareLook";

const WHY_WORDS: Record<ShareWhy, string> = {
  setting: "your setting is to ask",
  "kept out of git": "git keeps it out of the repo",
  "filtered by git": "git changes it on the way in",
  large: "it's large",
  many: "the agent is sharing many files",
  unknown: "",
};

export interface ShareRowProps {
  room: string;
  share: WaitingShare;
  /** Null when its repo isn't linked here now. */
  repoName: string | null;
  now: number;
  blockedWhy: string | null;
  give: RoomAction;
  /** The share the `give` line is about. */
  giving: string;
  onGive(): void;
  /** The share whose refusal is out; null when none is. */
  refusing: string | null;
  onRefuse(): void;
}

export function ShareRow(props: ShareRowProps) {
  const { room, share, repoName, now, blockedWhy, give, giving, onGive } = props;
  const { refusing, onRefuse } = props;
  const read = useRoomAction();
  const [review, setReview] = useState<ShareReview | null>(null);

  const lookAtIt = async () => {
    const done = await read.run(() => reviewShare(room, share.id), { lead: "Couldn't show it" });
    if (done) setReview(done.review);
  };

  return (
    <li>
      <span className={look.name}>
        <bdi>{visiblePath(share.name)}</bdi>
      </span>
      <div className={look.meta}>
        <span>
          from <code>{visiblePath(share.source)}</code>
        </span>
        <span>
          in <bdi>{repoName === null ? "a repo that isn't linked now" : plainName(repoName)}</bdi>
          {" ("}
          <code>{visiblePath(share.branch)}</code>)
        </span>
        <span>{formatSize(share.size)}</span>
        <span>{saidWhen(share.askedAt, now)}</span>
        <span>
          Asked by &quot;<bdi>{plainName(share.agent)}</bdi>&quot;
        </span>
        {WHY_WORDS[share.why] && <span>Waits because {WHY_WORDS[share.why]}.</span>}
      </div>
      <div className={`${look.acts} ${look.under}`}>
        <Button pending={read.isPending} onClick={lookAtIt}>
          Look at it
        </Button>
        <Button
          pending={refusing === share.id}
          offReason={refusing === null ? undefined : WAITING_WHY}
          onClick={onRefuse}
        >
          Don&apos;t share
        </Button>
        {refusing !== null && refusing !== share.id && (
          <span className={look.reason}>{WAITING_WHY}</span>
        )}
      </div>
      <div className={look.flag}>
        <ActionLine action={read} />
        {review && (
          <ShareLook
            key={review.sha256}
            room={room}
            review={review}
            blockedWhy={blockedWhy}
            give={give}
            isGiving={giving === share.id}
            onGive={onGive}
            onDrop={() => setReview(null)}
          />
        )}
      </div>
    </li>
  );
}
