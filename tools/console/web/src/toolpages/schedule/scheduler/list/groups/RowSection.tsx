// One section of the list (Your schedules, Agent waits, Tool schedules): its heading with the
// count, its entries (plain rows, tool groups, a source's error line) and its own `Show N more`
// (thirty entries at a time; a group counts as one).
import { useState } from "react";
import { Button, Mark } from "../../../../../ui";
import { groupOpenState } from "../../data/groups";
import { PAGE_ROWS } from "../../data/listModel";
import { SOURCE_SHAPE } from "../../data/rowWords";
import type { ErrorRow } from "../../data/types";
import type { RowSection } from "../../data/groups";
import type { OpenGroups } from "../hooks/useOpenGroups";
import styles from "../list.module.css";
import { ScheduleRow } from "../ScheduleRow";
import { SourceTag } from "../SourceTag";
import g from "./groups.module.css";
import { ToolGroupRow } from "./ToolGroupRow";
import type { SharedRowProps } from "./ToolGroupRow";

interface RowSectionProps extends SharedRowProps {
  section: RowSection;
  pinnedKey: string | null;
  openGroups: OpenGroups;
}

/** A source that couldn't be read: one line where its rows would be. */
function ErrorLine({ row }: { row: ErrorRow }) {
  return (
    <li className={styles.item}>
      <div className={styles.row}>
        <SourceTag shape={SOURCE_SHAPE[row.source]} word={row.sourceLabel} />
        <span className={styles.errorRow}>
          <Mark shape="cross" />
          {row.error}
        </span>
      </div>
    </li>
  );
}

/** A title click: on a save-forced group it dismisses the force (and closes a stored-open one); else it toggles. */
function onTitleClick(options: {
  isDismissClick: boolean;
  isStored: boolean;
  tool: string;
  openGroups: OpenGroups;
  dismiss: () => void;
}) {
  const { isDismissClick, isStored, tool, openGroups, dismiss } = options;
  if (!isDismissClick) return openGroups.toggle(tool);
  dismiss();
  if (isStored) openGroups.toggle(tool);
}

/** The section: heading, entries, Show N more. */
export function RowSectionView({ section, pinnedKey, openGroups, ...rest }: RowSectionProps) {
  const [shown, setShown] = useState(PAGE_ROWS);
  // The pinned key whose forced-open group the owner closed; a later save pins a new key.
  const [dismissedPin, setDismissedPin] = useState<string | null>(null);
  const headingId = `sched-section-${section.id}`;
  const { entries } = section;
  return (
    <section aria-labelledby={headingId} className={g.section}>
      <h3 id={headingId} className={`hud-label ${g.heading}`}>
        {section.title} ({entries.length})
      </h3>
      <ul className={styles.rows}>
        {entries.slice(0, shown).map((entry) => {
          if (entry.kind === "error") return <ErrorLine key={entry.key} row={entry} />;
          if (entry.kind === "row") {
            return (
              <ScheduleRow
                key={entry.key}
                row={entry}
                isPinned={entry.key === pinnedKey}
                {...rest}
              />
            );
          }
          const hasPin = entry.parts.some((part) => part.key === pinnedKey);
          const isStored = openGroups.isOpen(entry.tool);
          const state = groupOpenState({
            isStored,
            hasPin,
            isDismissed: dismissedPin === pinnedKey,
          });
          return (
            <ToolGroupRow
              key={entry.key}
              group={entry}
              isOpen={state.isOpen}
              onToggle={() =>
                onTitleClick({
                  isDismissClick: state.isDismissClick,
                  isStored,
                  tool: entry.tool,
                  openGroups,
                  dismiss: () => setDismissedPin(pinnedKey),
                })
              }
              pinnedKey={pinnedKey}
              {...rest}
            />
          );
        })}
      </ul>
      {entries.length > shown && (
        <p className={styles.more}>
          <Button onClick={() => setShown((count) => count + PAGE_ROWS)}>
            Show {entries.length - shown} more
          </Button>
        </p>
      )}
    </section>
  );
}
