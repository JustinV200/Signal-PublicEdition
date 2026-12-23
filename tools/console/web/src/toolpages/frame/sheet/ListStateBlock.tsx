// The frame's loading and error states for a page's view (ds3 frame spec 3.4),
// always in words with a mark, never a spinner alone. Empty is the shared
// EmptyState, which the frame builds from the page's `empty` words. Pages import
// this through the frame's entry point.
import type { PartError } from "../../../api";
import { Button, Mark } from "../../../ui";
import { HealthFix } from "../../../views/setup";
import styles from "./sheet.module.css";

interface ListStateBlockProps {
  kind: "loading" | "error";
  /** The tool's short name, as in `Reading Usage…`. */
  name: string;
  /** Why it couldn't be read; for `kind="error"`. */
  error?: PartError;
  onCheckAgain?: () => void;
}

/** `Reading <name>…`, or `✗ Couldn't read <name>: <why>` with the fix and Check again. */
export function ListStateBlock({ kind, name, error, onCheckAgain }: ListStateBlockProps) {
  if (kind === "loading") {
    return (
      <div className={styles.loading} role="status">
        <Mark shape="dashedRing" />
        <span>Reading {name}…</span>
      </div>
    );
  }
  return (
    <div className={styles.error}>
      <p className={styles.errorLead}>
        <Mark shape="cross" /> Couldn&apos;t read {name}: {error?.error ?? "no reason given"}
      </p>
      {error && (error.fix || error.command) && (
        <HealthFix fix={error.fix} command={error.command} />
      )}
      {onCheckAgain && <Button onClick={onCheckAgain}>Check again</Button>}
    </div>
  );
}
