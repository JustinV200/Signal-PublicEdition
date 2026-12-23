// The words around the checklist: whether the tools could be listed, and what Save would change.
import { look } from "../../../../../rooms";
import { Button, Mark } from "../../../../../ui";
import type { ChangeSet } from "../form";

export function ListState({ isFailed, isRead, retry }: ListStateProps) {
  if (isFailed) {
    return (
      <p className={look.line} role="status">
        ? Couldn&apos;t list this PC&apos;s tools, so you can only remove some.
        <Button onClick={retry}>Check again</Button>
      </p>
    );
  }
  if (isRead) return null;
  return (
    <p className={look.line} role="status">
      <Mark shape="dashedRing" /> Reading this PC&apos;s tools…
    </p>
  );
}

export interface ListStateProps {
  isFailed: boolean;
  isRead: boolean;
  retry(): void;
}

/** The pending change in words. `asks`: saving it opens the desktop dialog. */
export function Pending({ change, asks }: { change: ChangeSet; asks: boolean }) {
  const { add, remove } = change;
  if (add.length + remove.length === 0) return null;
  return (
    <p className={look.line} role="status">
      {add.length > 0 && <span>Adds: {add.join(", ")}.</span>}
      {remove.length > 0 && <span>Removes: {remove.join(", ")}.</span>}
      {add.length > 0 && asks && <span>Adding asks on this PC&apos;s desktop.</span>}
    </p>
  );
}
