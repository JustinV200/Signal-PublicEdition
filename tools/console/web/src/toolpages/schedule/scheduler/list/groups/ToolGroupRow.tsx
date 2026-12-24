// One tool's schedules as one row (G1 plan, decisions 2-5): the title is a native disclosure
// button (a list-row toggle, so it is not a ui/Button, which is for bordered actions), line 2 says
// how many parts and the next run, then flags with a mark and words (never colour alone). The
// parts are the ordinary rows; their list is always rendered (hidden while closed) so
// `aria-controls` resolves. Every string from a tool is a text node, never HTML.
import { CopyContextButton } from "../../../../../context";
import { Mark } from "../../../../../ui";
import { countWords, groupLineTwo, groupPlan } from "../../data/groups";
import type { ToolGroup } from "../../data/groups";
import { displayName } from "../../data/rowWords";
import { queuedNote } from "../hooks/queuedNote";
import styles from "../list.module.css";
import { ScheduleRow } from "../ScheduleRow";
import type { ScheduleRowProps } from "../ScheduleRow";
import { scheduleContext } from "../scheduleContext";
import { SourceTag } from "../SourceTag";
import { GroupButtons } from "./GroupButtons";
import g from "./groups.module.css";

/** The label column's word for a group of a tool's own schedules. */
const GROUP_WORD = "Built in";

/** What every row in the list shares (RowSection passes it to groups and plain rows alike). */
export type SharedRowProps = Omit<ScheduleRowProps, "row" | "isPinned">;

interface ToolGroupRowProps extends SharedRowProps {
  group: ToolGroup;
  isOpen: boolean;
  onToggle: () => void;
  pinnedKey: string | null;
}

/** The group's row, with its parts below it. */
export function ToolGroupRow({ group, isOpen, onToggle, pinnedKey, ...rest }: ToolGroupRowProps) {
  const { now, actions } = rest;
  const partsId = `sched-group-${group.tool}`;
  const paused = countWords(group.summary.pausedCount, "paused");
  const failing = countWords(group.summary.failingCount, "failing");
  const outside = countWords(group.summary.outsideCount, "changed outside Signal");
  const { runPart } = groupPlan(group);
  const runNote = runPart ? queuedNote(runPart, actions.queued) : null;
  const hasToolPart = group.parts.some((part) => part.source === "tool");
  const failedParts = group.parts.filter((part) => actions.failed.has(part.key));
  return (
    <li className={styles.item}>
      <div className={styles.row}>
        <SourceTag shape={hasToolPart ? "hexagon" : "grid"} word={GROUP_WORD} />
        <span className={styles.head}>
          <button
            type="button"
            className={g.disclosure}
            aria-expanded={isOpen}
            aria-controls={partsId}
            onClick={onToggle}
            title={group.title}
          >
            <span className={g.caret} aria-hidden="true">
              <Mark shape="triangle" />
            </span>
            <span className={`${styles.name} ${g.title}`}>{group.title}</span>
          </button>
        </span>
        <span className={styles.acts}>
          <GroupButtons group={group} actions={actions} />
        </span>
        <span className={styles.l2}>
          <span>{groupLineTwo(group.summary, now)}</span>
          {paused && (
            <span className={g.flag}>
              <Mark shape="square" />
              {paused}
            </span>
          )}
          {failing && (
            <span className={`${g.flag} ${g.flagBad}`}>
              <Mark shape="cross" />
              {failing}
            </span>
          )}
          {outside && (
            <span className={g.flag}>
              <Mark shape="diamond" />
              {outside}
            </span>
          )}
        </span>
        {runNote && <span className={styles.note}>{runNote}</span>}
        {!isOpen &&
          failedParts.map((part) => (
            <span key={part.key} className={styles.failLine}>
              <Mark shape="cross" />
              failed: {displayName(part)}: {actions.failed.get(part.key)}
              <CopyContextButton
                info={() => scheduleContext(part, rest.platform, actions.failed.get(part.key))}
              />
            </span>
          ))}
      </div>
      <ul id={partsId} className={`${styles.rows} ${g.parts}`} hidden={!isOpen}>
        {group.parts.map((part) => (
          <ScheduleRow key={part.key} row={part} isPinned={part.key === pinnedKey} {...rest} />
        ))}
      </ul>
    </li>
  );
}
