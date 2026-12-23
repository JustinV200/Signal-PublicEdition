// What follows a Tools row's name (ds1 5.1 Name cell): `tab: <name>` when the tool's page name
// differs from the row's, a hidden tab's badge as a chip, then Open page. Passed to the health list as `renderAfterName`.
import type { ToolHealth } from "../../../api";
import { Button } from "../../../ui";
import styles from "./tools.module.css";

interface ToolNameExtrasProps {
  row: ToolHealth;
  /** The hidden tab's words (`2 new`), if it has any. */
  badge: string | undefined;
  /** A set-up tool with a page, tab shown or not, Active on or off. */
  canOpen: boolean;
  /** The tool's tab and page name; null when it has no page. */
  tabName: string | null;
  onOpen: (tool: string) => void;
}

/** The chip and Open page for one row; nothing when neither applies. */
export function ToolNameExtras({ row, badge, canOpen, tabName, onOpen }: ToolNameExtrasProps) {
  // The row names the tool (Gmail); its tab and page may use another word (Mail).
  const showsTabName = tabName !== null && tabName.toLowerCase() !== row.name.toLowerCase();
  if (!badge && !canOpen && !showsTabName) return null;
  return (
    <>
      {showsTabName && <span className={styles.meta}>tab: {tabName}</span>}
      {badge && (
        <span className={styles.chip} title="This tab is hidden, so its badge shows here">
          {badge}
        </span>
      )}
      {canOpen && <Button onClick={() => onOpen(row.id)}>Open page</Button>}
    </>
  );
}
