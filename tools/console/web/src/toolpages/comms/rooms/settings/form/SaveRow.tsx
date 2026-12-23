// Save and Discard under an edit. Nothing in Settings saves without a click on its own button.
import { ActionLine, look, WarnText } from "../../../../../rooms";
import type { RoomAction } from "../../../../../rooms";
import { Button } from "../../../../../ui";
import type { Known } from "./known";
import type { Draft } from "./useDraft";

export interface SaveRowProps<T> {
  draft: Draft<T>;
  known: Known<T>;
  /** The section's own reason Save is off (standing, role, a blank field); null when none. */
  reason: string | null;
  action: RoomAction;
  /** Their newer value in words, for the line that says it changed. */
  words(value: T): string;
  /** Writes `draft.value`; discards the draft only once the save went through, then reads again. */
  onSave(): void;
  /** The route opens the desktop dialog. */
  usesDialog?: boolean;
}

/** Why Save is off, first match wins; null when it may be pressed. */
function saveBlock<T>({ draft, known, reason }: SaveRowProps<T>): string | null {
  if (!draft.isTouched) return "nothing changed";
  if (known.kind !== "known") return "couldn't check this just now";
  if (draft.isStale) return "choose one first";
  return reason;
}

export function SaveRow<T>(props: SaveRowProps<T>) {
  const { draft, known, action, words, onSave, usesDialog } = props;
  const why = saveBlock(props);
  return (
    <>
      {draft.isStale && known.kind === "known" && (
        <p className={look.line} role="status">
          <WarnText>This changed while you were editing. It is now {words(known.value)}.</WarnText>
          <Button onClick={draft.discard}>Use theirs</Button>
          <Button onClick={draft.keepMine}>Keep mine</Button>
        </p>
      )}
      <div className={look.buttons}>
        <Button offReason={why ?? undefined} pending={action.isPending} onClick={onSave}>
          Save
        </Button>
        {draft.isTouched && <Button onClick={draft.discard}>Discard</Button>}
        {why && why !== "nothing changed" && <span className={look.reason}>{why}</span>}
      </div>
      <ActionLine action={action} usesDialog={usesDialog} />
    </>
  );
}
