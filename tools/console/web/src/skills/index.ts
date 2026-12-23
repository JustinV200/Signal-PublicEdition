// Public entry point of the shared skills package: what the composer's skills list and
// Settings > Skills both use.
export { SourceTag } from "./SourceTag";
export { sourceLook } from "./sourceLook";
export type { SourceLook } from "./sourceLook";
export { listWords } from "./words";
export { ImportPanel } from "./panels/ImportPanel";
export { useImport } from "./panels/useImport";
export { MakePanel } from "./panels/MakePanel";
export { useMake } from "./panels/useMake";
export { ReviewScreen } from "./review/ReviewScreen";
// The review's parts, for a room skill's review (Settings in a room).
export { ReviewBody } from "./review/ReviewBody";
export { CutName } from "./review/ReviewFacts";
export { drawNext } from "./review/reading/drawing";
export type { Reading } from "./review/reading/readReview";
export { useAsked } from "./review/reading/useAsked";
export { useReading } from "./review/reading/useReading";
export { approveOff, changedSince, filesWords, pathWords, shortHash } from "./review/reviewModel";
export type { Asked } from "./review/reviewModel";
export { binaryCount, notShownCount, warningCount, warningsWords } from "./review/warnings";
export { RemoveQuestion } from "./RemoveQuestion";

/** Settings > Skills' root id; the composer's All skills… scrolls to it. */
export const SKILLS_SECTION_ID = "settings-skills";
