// One brief entry (ds4 comms spec 5): the kind as a word and a mark with its ref, the title (two
// lines, three on the phone, the full text as its tooltip), Ask Main, the detail, and a meta line (priority, source,
// time, `outside text`, `seen · still open`, `undoable`). The title, detail and source come
// from sessions and producers, some from mail or texts: all of it renders as text.
import type { ListState } from "../../frame";
import { AskMain, StateTag, styles as common, whenShort } from "../shared";
import { kindLook } from "./briefWords";
import type { BriefEntry } from "./parse";
import styles from "./brief.module.css";

const OUTSIDE_TIP = "its text came from outside (mail, texts, invites)";
const UNDO_CAPTION = "To undo it, ask Main: it says what the undo does and waits for your yes.";
/** Priorities that read in 600 with the warning colour (the word carries the meaning). */
const LOUD = new Set(["urgent", "high"]);

/** The row for `entry`; `isSeen` marks a wait the bookmark already passed. */
export function EntryRow({
  entry,
  isSeen,
  now,
  state,
}: {
  entry: BriefEntry;
  isSeen: boolean;
  now: number;
  state: ListState;
}) {
  const look = kindLook(entry.kind);
  return (
    <li className={common.row}>
      <div className={common.line1}>
        <span className={common.tag}>
          <StateTag shape={look.shape} word={look.word} isStrong />
          <code className={styles.ref}>{entry.ref}</code>
        </span>
        <span className={styles.title} title={entry.title}>
          {entry.title}
        </span>
        <span className={common.acts}>
          <AskMain state={state} text={`About brief item ${entry.ref}: `} />
        </span>
        {entry.detail && <span className={`${common.under} ${styles.detail}`}>{entry.detail}</span>}
        <span className={`${common.under} ${common.meta}`}>
          {entry.priority !== "normal" && (
            <span className={LOUD.has(entry.priority) ? common.warnline : undefined}>
              {entry.priority}
            </span>
          )}
          <span>{entry.source}</span>
          {entry.at && <span>{whenShort(entry.at, now)}</span>}
          {entry.isUntrusted && <span title={OUTSIDE_TIP}>outside text</span>}
          {isSeen && <span>seen · still open</span>}
          {entry.hasUndo && <span>undoable</span>}
        </span>
        {entry.hasUndo && (
          <span className={`${common.under} ${common.caption}`}>{UNDO_CAPTION}</span>
        )}
      </div>
    </li>
  );
}
