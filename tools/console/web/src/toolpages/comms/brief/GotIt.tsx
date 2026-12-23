// The brief page's `Got it, all seen` (ds4 comms spec 5): marks the entries the page showed as
// seen. Primary while anything is past the bookmark, else off with the reason `nothing new to
// mark`. It posts the newest seq shown, so an entry that arrived after the last poll stays new.
import { useState } from "react";
import { isDict, numberOrNull, postToolAction } from "../../../api";
import { Button } from "../../../ui";
import { styles } from "../shared";
import type { BriefData } from "./parse";
import brief from "./brief.module.css";

const ACK_PATH = "/api/tools/brief/ack";
const NOTHING_NEW = "nothing new to mark";
const REASON =
  "moves your bookmark to the newest item here; open waits stay until they're resolved";

interface GotItProps {
  view: BriefData;
  /** Called with the bookmark after a mark that worked. */
  onMarked: (through: number) => void;
}

/** The button, its reason and a failure's words. */
export function GotIt({ view, onMarked }: GotItProps) {
  const [isWorking, setIsWorking] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const hasNew = view.latestSeq > view.through;
  const mark = async () => {
    setIsWorking(true);
    setFailure(null);
    try {
      const reply = await postToolAction(ACK_PATH, { through: view.latestSeq });
      onMarked((isDict(reply) ? numberOrNull(reply.through) : null) ?? view.latestSeq);
    } catch (error) {
      setFailure(error instanceof Error ? error.message : String(error));
    }
    setIsWorking(false);
  };
  return (
    <div className={brief.gotIt}>
      <Button
        primary={hasNew}
        pending={isWorking}
        disabledReason={hasNew ? undefined : NOTHING_NEW}
        onClick={() => void mark()}
      >
        Got it, all seen
      </Button>
      <span className={styles.quiet}>{REASON}</span>
      {failure && <span className={styles.warnline}>failed: {failure}</span>}
    </div>
  );
}
