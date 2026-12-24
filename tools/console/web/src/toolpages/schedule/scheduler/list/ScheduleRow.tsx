// One schedule row (ds7 2.2): label column (source), name and state, buttons, then line 2
// (trigger, how it's checked, next run, since), a Blocked or Missing caption, line 3 (last run,
// action, who made it) and, when asked, the run history. Every string from an item, agent or
// tool is a text node, never HTML. Right-click copies its context for an agent; a row whose last
// run or last click failed also has a button for that.
import { Fragment, useState } from "react";
import type { ReactNode } from "react";
import { CopyContextButton, useCopyContext } from "../../../../context";
import { Mark } from "../../../../ui";
import type { NameOf } from "../data/actionWords";
import {
  captionOf,
  displayName,
  isNamedByTrigger,
  lineThree,
  lineTwo,
  SOURCE_SHAPE,
  sourceWord,
} from "../data/rowWords";
import type { LineThree } from "../data/rowWords";
import type { ScheduleRow as ScheduleRowData } from "../data/types";
import { HistoryBlock } from "./HistoryBlock";
import styles from "./list.module.css";
import { RowButtons } from "./buttons";
import { SourceTag } from "./SourceTag";
import { scheduleContext } from "./scheduleContext";
import { StateWord } from "./StateWord";
import type { Nav } from "./hooks/useNav";
import type { RowActions } from "./hooks/useRowActions";
import { queuedNote } from "./hooks/queuedNote";

const SEPARATOR = "·";

export interface ScheduleRowProps {
  row: ScheduleRowData;
  now: Date;
  nameOf: NameOf;
  actions: RowActions;
  nav: Nav;
  /** Opens the form on this row. */
  onEdit: (row: ScheduleRowData) => void;
  /** The row a save just made or changed: raised once, held first in the list. */
  isPinned: boolean;
  /** The health check's words while writes are off. */
  writesOff: string | undefined;
  /** Windows or Linux: whose task history a setup row points to. */
  platform: "windows" | "linux";
}

/** Line 3's first part: the last run with its result, or the queued note. */
function lastRunPart(three: LineThree, queuedNote: string | null): ReactNode {
  if (queuedNote) return queuedNote;
  const { result, reason } = three;
  if (!result) return reason ? `${three.when} ${SEPARATOR} ${reason}` : three.when;
  return (
    <>
      {three.when}{" "}
      <span className={`${styles.result} ${result.isBad ? styles.bad : ""}`}>
        <Mark shape={result.shape} />
        {reason ? `${result.word}:` : result.word}
      </span>
      {reason && ` ${reason}`}
    </>
  );
}

function LineThreeView({ three, queuedNote }: { three: LineThree; queuedNote: string | null }) {
  const parts = [lastRunPart(three, queuedNote), three.action && `→ ${three.action}`, three.madeBy];
  const shown = parts.filter((part): part is ReactNode => Boolean(part));
  return (
    <span className={styles.l3}>
      {shown.map((part, index) => (
        <Fragment key={index}>
          {index > 0 && <span>{SEPARATOR}</span>}
          <span>{part}</span>
        </Fragment>
      ))}
    </span>
  );
}

/** Where a setup task's history lives, in words (no block: the OS keeps it). */
function setupHistoryWords(platform: "windows" | "linux"): string {
  return platform === "linux"
    ? "systemd keeps this timer's history."
    : "Task Scheduler keeps this task's history.";
}

/** The row for `row`. */
export function ScheduleRow({
  row,
  now,
  nameOf,
  actions,
  nav,
  onEdit,
  isPinned,
  writesOff,
  platform,
}: ScheduleRowProps) {
  const [isHistoryOpen, setIsHistoryOpen] = useState(false);
  const name = displayName(row);
  const caption = captionOf(row);
  const two = lineTwo(row, now);
  const three = lineThree(row, now, nameOf);
  const queuedWords = queuedNote(row, actions.queued);
  const failed = actions.failed.get(row.key);
  const info = () => scheduleContext(row, platform, failed);
  const context = useCopyContext(info);
  return (
    <li
      className={`${styles.item} ${row.state === "blocked" ? styles.blocked : ""} ${isPinned ? "anim-row" : ""}`}
      onContextMenu={context.onContextMenu}
    >
      {context.menu}
      <div className={styles.row}>
        <SourceTag shape={SOURCE_SHAPE[row.source]} word={sourceWord(row, nameOf)} />
        <span className={styles.head}>
          <span
            className={isNamedByTrigger(row) ? `${styles.name} ${styles.trig}` : styles.name}
            title={name}
          >
            {name}
          </span>
          <StateWord state={row.state} />
        </span>
        <span className={styles.acts}>
          <RowButtons
            row={row}
            writesOff={writesOff}
            actions={actions}
            nav={nav}
            onEdit={() => onEdit(row)}
            agentName={sourceWord(row, nameOf)}
            platform={platform}
            isHistoryOpen={isHistoryOpen}
            onToggleHistory={() => setIsHistoryOpen((isOpen) => !isOpen)}
          />
        </span>
        {two.length > 0 && <span className={styles.l2}>{two.join(` ${SEPARATOR} `)}</span>}
        {caption && <span className={styles.cap}>{caption}</span>}
        {three && <LineThreeView three={three} queuedNote={queuedWords} />}
        {row.source === "setup" && three && (
          <span className={styles.note}>{setupHistoryWords(platform)}</span>
        )}
        {failed && (
          <span className={styles.failLine}>
            <Mark shape="cross" />
            failed: {failed}
          </span>
        )}
        {(failed || three?.result?.isBad) && (
          <span className={styles.note}>
            <CopyContextButton info={info} />
          </span>
        )}
        {isHistoryOpen && <HistoryBlock row={row} now={now} nav={nav} />}
      </div>
    </li>
  );
}
