// The side column's STATUS section (ds3 frame spec 3.6): `checked Ns ago`, Check
// again, and the rows from statusRows. The check row repeats its state as a mark
// and a bold word (never colour alone) and carries the fix and command when the
// check gives them. Text from setup is rendered as text.
import { Button, Mark } from "../../../ui";
import { checkedAgo } from "../../../time";
import { useStore } from "../../../state";
import { HealthFix } from "../../../views/setup";
import type { PartError } from "../../../api";
import type { ToolPageSnapshot } from "../data/mergeRead";
import { statusRows } from "./statusRows";
import styles from "./side.module.css";
import type { ToolPageState } from "../..";

interface StatusPanelProps {
  tool: string;
  name: string;
  state: ToolPageState;
  snapshot: ToolPageSnapshot;
  isChecking: boolean;
  onCheckAgain: () => void;
  /** Epoch ms for the `checked Ns ago` words. */
  now: number;
}

/** `Not updating: <why>` while the last status read failed, else `checked 20s ago`. */
function checkedWords(error: PartError | null, checkedAt: string | undefined, now: number): string {
  if (error) return `Not updating: ${error.error}`;
  if (!checkedAt) return "checking…";
  return checkedAgo(checkedAt, now);
}

/** The STATUS section. */
export function StatusPanel({
  tool,
  name,
  state,
  snapshot,
  isChecking,
  onCheckAgain,
  now,
}: StatusPanelProps) {
  const { state: app, dispatch } = useStore();
  const rows = app.toolSwitches ?? [];
  const status = snapshot.status.data;
  const lines = statusRows({
    tool,
    name,
    state,
    switchRow: rows.find((row) => row.id === tool) ?? null,
    allRows: rows,
    status,
  });
  return (
    <section className={styles.section} aria-labelledby="frame-status-h">
      <div className={styles.sectionHead}>
        <h2 id="frame-status-h" className="hud-label">
          Status
        </h2>
        <span className={styles.headWords}>
          {/* Announced only when a read fails; the ticking `checked Ns ago` stays silent. */}
          <span role={snapshot.status.error ? "status" : undefined}>
            {checkedWords(snapshot.status.error, status?.checkedAt, now)}
          </span>
          <Button onClick={onCheckAgain} pending={isChecking}>
            Check again
          </Button>
        </span>
      </div>
      <ul className={styles.facts}>
        {lines.map((line) => (
          <li key={line.key}>
            <span className={styles.key}>{line.name}</span>
            <span className={styles.val}>
              {line.item && (
                <>
                  <span className={styles.state}>
                    <Mark shape={line.item.look.mark} />
                    <strong>{line.item.look.label}</strong>
                  </span>
                  {line.item.words && <span>· {line.item.words}</span>}
                  {line.item.note && <span className={styles.quiet}>[{line.item.note}]</span>}
                </>
              )}
              {line.words && <span>{line.words}</span>}
              {line.hasLink && (
                <Button onClick={() => dispatch({ type: "view", view: "system" })}>
                  Change in Settings &gt; Tools
                </Button>
              )}
            </span>
            {line.item && (line.item.fix || line.item.command) && (
              <HealthFix fix={line.item.fix} command={line.item.command} className={styles.fix} />
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
