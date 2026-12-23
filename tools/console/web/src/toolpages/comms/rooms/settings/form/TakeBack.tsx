// Turning something off: one click, no question, no dialog. Nothing greys it but its own
// running write: not a cut link, a failed read, the room's mode or an unsaved edit.
import { useState } from "react";
import { ActionLine, useRoomAction } from "../../../../../rooms";
import type { RunOptions } from "../../../../../rooms";
import type { RoomsResult } from "../../../../../api/rooms";
import { Button } from "../../../../../ui";
import type { DoneWords } from "./known";

export interface TakeBackProps {
  label: string;
  done: DoneWords;
  run(): Promise<RoomsResult>;
  /** After every answer, done or not: read again. */
  onSettled(): void;
  /** `mayBeOn`. Keep this component mounted either way, so its result line stays. */
  isOffered: boolean;
}

export function TakeBack({ label, done, run, onSettled, isOffered }: TakeBackProps) {
  // Its own action, so another write in the section doesn't hold it up.
  const action = useRoomAction();
  // Offered again means it is back on: `✓ ... off` from the last time would now be untrue.
  const [wasOffered, setWasOffered] = useState(isOffered);
  if (wasOffered !== isOffered) {
    setWasOffered(isOffered);
    if (isOffered) action.clear();
  }
  const takeBack = async () => {
    const options: RunOptions = { lead: "Not turned off" };
    await action.run(async () => {
      const result = await run();
      if (result.kind === "done") options.done = typeof done === "string" ? done : done(result);
      return result;
    }, options);
    onSettled();
  };
  return (
    <>
      {isOffered && (
        <div>
          <Button pending={action.isPending} onClick={() => void takeBack()}>
            {label}
          </Button>
        </div>
      )}
      <ActionLine action={action} />
    </>
  );
}
