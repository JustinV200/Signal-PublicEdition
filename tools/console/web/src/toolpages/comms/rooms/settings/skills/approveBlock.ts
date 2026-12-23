// Why Approve is off for a room skill's review; null only when everything it hands the agent has
// been drawn, or said plainly not to be, for a moment. Pure.
import type { RoomSkillReview } from "../../../../../api/rooms";
import { approveOff, notShownCount } from "../../../../../skills";
import type { Asked, Reading } from "../../../../../skills";

/** How long a review's text is on screen before Approve can be pressed. */
export const SETTLE_MS = 1500;

export interface ApproveBlock {
  words: string;
  /** Nothing the reader does will lift it: the words stand where the button would. */
  isFinal: boolean;
}

/** Files that should be text and came without it. */
const missingText = (review: RoomSkillReview) =>
  review.files.filter((file) => !file.binary && typeof file.text !== "string").length;

export function approveBlock(
  review: RoomSkillReview,
  reading: Reading | "failed" | null,
  asked: ReadonlyMap<number, Asked>,
  isSettled: boolean,
): ApproveBlock | null {
  const final = (words: string) => ({ words, isFinal: true });
  const wait = (words: string) => ({ words, isFinal: false });
  if (!review.digest) return final("This review isn't complete, so it can't be approved.");
  const missing = missingText(review);
  if (missing > 0) {
    const whose = missing === 1 ? "1 file's text is" : `${missing} files' text is`;
    return final(`${whose} missing, so this skill can't be approved.`);
  }
  const off = approveOff(reading);
  if (off) return wait(off);
  const left = notShownCount(reading, asked);
  if (left > 0) {
    const which = left === 1 ? "1 file isn't" : `${left} files aren't`;
    return wait(`${which} shown to the end yet.`);
  }
  return isSettled ? null : wait("one moment");
}
