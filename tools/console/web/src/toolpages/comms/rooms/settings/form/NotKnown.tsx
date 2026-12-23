// The line that stands where a setting can't be drawn: still reading, not built, or unread.
import { look, NOT_BUILT_WORDS } from "../../../../../rooms";
import { Button, Mark } from "../../../../../ui";
import type { Known } from "./known";

export interface NotKnownProps {
  known: Known<unknown>;
  /** The words after `Couldn't load`: `who pays`. */
  what: string;
  onRetry(): void;
}

/** Nothing for a known value; the caller draws its control then. */
export function NotKnown({ known, what, onRetry }: NotKnownProps) {
  if (known.kind === "known") return null;
  if (known.kind === "reading") {
    return (
      <p className={look.line} role="status">
        <Mark shape="dashedRing" /> Reading…
      </p>
    );
  }
  if (known.kind === "notBuilt") return <p className={look.hint}>{NOT_BUILT_WORDS}</p>;
  return (
    <p className={look.line} role="status">
      ? Couldn&apos;t load {what}.<Button onClick={onRetry}>Check again</Button>
    </p>
  );
}
