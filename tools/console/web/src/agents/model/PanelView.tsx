// What an agent's model panel says, top to bottom: why this model, Claude's usage, then what it
// could switch to, or why that can't be read. It only draws; ModelPanel reads and switches.
import type { AgentNode, ModelMenu, ModelOption } from "../../api";
import { Button, Mark } from "../../ui";
import styles from "./model.module.css";
import { modelText, NO_REASON, readFailedWords, TIER_LEGEND } from "./modelWords";
import { OptionGroup } from "./OptionGroup";

export interface PanelViewProps {
  node: AgentNode;
  menu: ModelMenu | null;
  /** Why the models couldn't be read. */
  error: string | null;
  onRetry: () => void;
  /** The label of the model being switched to; null when none is. */
  savingLabel: string | null;
  /** The last switch's failure, as a sentence. */
  failure: string | null;
  activeRef: string | null;
  onRowFocus: (ref: string) => void;
  onPick: (option: ModelOption) => void;
}

/** The panel's contents. */
export function PanelView(props: PanelViewProps) {
  const { node, menu } = props;
  return (
    <>
      <div className={styles.why}>
        <h4>Why {modelText(node)}</h4>
        <p>{node.modelWhy ?? NO_REASON}</p>
        {menu?.usage && <p className={styles.usage}>Usage: {menu.usage}</p>}
      </div>
      <h4 className={styles.switchTitle}>Switch to</h4>
      <Choices {...props} />
    </>
  );
}

/** The groups, or the reading and failed states in their place. */
function Choices(props: PanelViewProps) {
  const { menu, error, onRetry, savingLabel, failure, activeRef, onRowFocus, onPick } = props;
  if (error) {
    return (
      <>
        <p className={styles.line} role="alert">
          <Mark shape="cross" /> {readFailedWords(error)}
        </p>
        <span className={styles.more}>
          <Button onClick={onRetry}>Try again</Button>
        </span>
      </>
    );
  }
  if (!menu) {
    return (
      <p className={styles.line} role="status">
        <Mark shape="half" /> Reading the models…
      </p>
    );
  }
  return (
    <>
      {failure && (
        <p className={styles.line} role="alert">
          <Mark shape="cross" /> {failure}
        </p>
      )}
      {menu.refused && (
        <p className={styles.line}>
          <Mark shape="cross" /> {menu.refused}
        </p>
      )}
      {savingLabel && (
        <p className={styles.line} role="status">
          <Mark shape="half" /> Switching to {savingLabel}…
        </p>
      )}
      {menu.groups.map((group) => (
        <OptionGroup
          key={group.source}
          group={group}
          isOff={menu.refused !== null || savingLabel !== null}
          activeRef={activeRef}
          onRowFocus={onRowFocus}
          onPick={onPick}
        />
      ))}
      <p className={styles.legend}>{TIER_LEGEND}</p>
    </>
  );
}
