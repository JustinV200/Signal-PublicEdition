// The Tools list as markup (ds1 5.1): the rows in their registry groups (Core,
// Everyday, Hardware, Extras), each group one health list with the row's switches, note,
// hidden-tab chip and Open page. Presentational: ToolsList holds the reads and state.
import type { ToolHealth } from "../../../api";
import { ToolSwitchCells, ToolSwitchNote } from "./switches";
import type { ToolSwitches } from "./switches";
import { groupTools, ToolHealthList } from "../../../views/setup";
import type { ButtonLook } from "../../../views/setup";
import { ToolNameExtras } from "./ToolNameExtras";
import styles from "./tools.module.css";

interface ToolsListViewProps {
  /** setup status rows, registry order. */
  rows: readonly ToolHealth[];
  /** c01's hook state. */
  sw: ToolSwitches;
  addButton: ButtonLook;
  onAdd: () => void;
  /** Hidden tabs' words by tool id. */
  badges: ReadonlyMap<string, string>;
  /** The tool's page name (its tab's word); null when it has none. */
  pageName: (tool: string) => string | null;
  onOpenPage: (tool: string) => void;
}

/** The tools in their groups, each group a ToolHealthList with the switches. */
export function ToolsListView({
  rows,
  sw,
  addButton,
  onAdd,
  badges,
  pageName,
  onOpenPage,
}: ToolsListViewProps) {
  return (
    <div className={styles.groups}>
      {groupTools(rows).map((group) => (
        <div key={group.name}>
          <h3 className={styles.groupHead}>{group.name}</h3>
          <ToolHealthList
            rows={group.tools}
            onAdd={onAdd}
            addButton={addButton}
            renderSwitches={(row) => <ToolSwitchCells row={row} sw={sw} />}
            renderBelow={(row) => <ToolSwitchNote row={row} sw={sw} />}
            renderAfterName={(row) => (
              <ToolNameExtras
                row={row}
                badge={badges.get(row.id)}
                canOpen={row.state !== "not_set_up" && pageName(row.id) !== null}
                tabName={pageName(row.id)}
                onOpen={onOpenPage}
              />
            )}
          />
        </div>
      ))}
    </div>
  );
}
