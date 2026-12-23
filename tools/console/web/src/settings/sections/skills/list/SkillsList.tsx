// The Skills list body (ds2 2): the search box, then Not approved (Making rows, waiting
// imports), then Skills. With nothing at all it shows the empty state instead.
import type { CatalogSkill, PendingImport } from "../../../../api";
import { EmptyState } from "../../../../empty";
import { MakingRow } from "./MakingRow";
import { PendingRow } from "./PendingRow";
import { SkillRow } from "./SkillRow";
import styles from "./list.module.css";
import { rowNote } from "./listModel";
import type { SkillGroups } from "./listModel";

interface SkillsListProps {
  groups: SkillGroups;
  catalog: readonly CatalogSkill[];
  /** How many waiting imports and Making rows exist before the search filters them. */
  totalPending: number;
  query: string;
  /** The id of the Making row whose Stop is running, or null. */
  stoppingId: string | null;
  onQuery: (query: string) => void;
  onReview: (name: string) => void;
  onRemove: (name: string) => void;
  onOpenHome: (id: string) => void;
  onStop: (id: string) => void;
}

/** The search box and both groups. */
export function SkillsList(props: SkillsListProps) {
  const { groups, catalog, query, stoppingId } = props;
  if (!catalog.length && !props.totalPending) {
    return (
      <EmptyState label="No skills yet">
        Import one, or make one with Claude. Signal&apos;s own skills show here once this checkout
        has some.
      </EmptyState>
    );
  }
  const notApproved = groups.making.length + groups.pending.length;
  return (
    <div>
      <input
        type="search"
        className={styles.search}
        placeholder="Search skills…"
        aria-label="Search skills"
        value={query}
        onChange={(event) => props.onQuery(event.target.value)}
      />
      {groups.isNoMatch && <p className={styles.line}>No skill matches &ldquo;{query}&rdquo;.</p>}
      {notApproved > 0 && (
        <>
          <h3 className={styles.eyebrow}>Not approved ({notApproved})</h3>
          <ul className={styles.list}>
            {groups.making.map((row) => (
              <MakingRow
                key={row.id}
                row={row}
                isStopping={stoppingId === row.id}
                onOpenHome={props.onOpenHome}
                onStop={props.onStop}
              />
            ))}
            {groups.pending.map((row: PendingImport) => (
              <PendingRow
                key={row.name}
                row={row}
                onReview={props.onReview}
                onRemove={props.onRemove}
              />
            ))}
          </ul>
        </>
      )}
      {groups.skills.length > 0 && (
        <>
          <h3 className={styles.eyebrow}>Skills ({groups.skills.length})</h3>
          <ul className={styles.list}>
            {groups.skills.map((skill) => (
              <SkillRow
                key={skill.path || skill.name}
                skill={skill}
                note={rowNote(skill, catalog)}
              />
            ))}
          </ul>
        </>
      )}
    </div>
  );
}
