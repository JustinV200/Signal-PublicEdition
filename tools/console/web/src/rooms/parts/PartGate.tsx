// The loading, error and stale states every part of a room shares (spec 19).
import type { ReactNode } from "react";
import { Button, Mark } from "../../ui";
import type { PartView } from "../live/roomReads";
import look from "../look/look.module.css";
import { FixLines } from "./FixLines";

interface PartGateProps<T> {
  part: PartView<T>;
  /** The words after `Reading`: `members`. */
  what: string;
  onRetry(): void;
  children(data: T): ReactNode;
}

/** Draws `children` once there is data, else why there is none. */
export function PartGate<T>({ part, what, onRetry, children }: PartGateProps<T>) {
  const { data, error } = part;
  if (data !== null) {
    return (
      <>
        {error && (
          <p className={look.line} role="status">
            <Mark shape="half" /> Not updating: {error.error}
            <Button onClick={onRetry}>Check again</Button>
          </p>
        )}
        {children(data)}
      </>
    );
  }
  if (!error) {
    return (
      <p className={look.line} role="status">
        <Mark shape="dashedRing" /> Reading {what}…
      </p>
    );
  }
  return (
    <div className={look.line} role="alert">
      <span className={look.error}>
        <Mark shape="cross" /> Couldn&apos;t read {what}: {error.error}
      </span>
      <FixLines fix={error.fix} command={error.command} />
      <Button onClick={onRetry}>Check again</Button>
    </div>
  );
}
