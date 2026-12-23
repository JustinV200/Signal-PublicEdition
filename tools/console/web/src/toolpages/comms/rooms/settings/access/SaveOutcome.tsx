// How the two calls of one `Save tools` ended, and what can still be used after a removal.
import { ActionLine, look, WarnText } from "../../../../../rooms";
import { Mark } from "../../../../../ui";
import { stillOn } from "./picks";
import { NOT_SENT } from "./useSavePicks";
import type { useSavePicks } from "./useSavePicks";

export interface SaveOutcomeProps {
  saving: ReturnType<typeof useSavePicks>;
  /** Whether the addition goes through the desktop dialog. */
  usesDialog: boolean;
  /** What is on now. */
  saved: string[];
  isFullAuto: boolean;
}

export function SaveOutcome({ saving, usesDialog, saved, isFullAuto }: SaveOutcomeProps) {
  const { removal, addition, removed, isSkipped } = saving;
  const access = { toolPicks: saved, fullAuto: isFullAuto };
  const left = removed.length > 0 ? stillOn(access, removed) : [];
  return (
    <>
      <ActionLine action={removal} />
      {isSkipped && <p className={look.line}>{NOT_SENT}</p>}
      <ActionLine action={addition} usesDialog={usesDialog} />
      {left.map(({ isWarning, words }) => (
        <p key={words} className={look.line} role="status">
          {isWarning ? (
            <WarnText>{words}</WarnText>
          ) : (
            <>
              <Mark shape="check" /> {words}
            </>
          )}
        </p>
      ))}
    </>
  );
}
