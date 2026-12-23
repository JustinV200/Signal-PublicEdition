// The page's header (ds3 frame spec 3.1): the h1 (the page's short name), the
// state line (a mark, a bold word and the check's words), and the Advanced button.
// It renders at once from the shell's D5 state, before any status read.
import type { ToolHealth } from "../../../api";
import { Button, Mark } from "../../../ui";
import type { ToolPageState } from "../..";
import styles from "./head.module.css";
import { stateLineOf } from "./stateLine";

interface FrameHeadProps {
  /** The h1's id, which names the article. */
  headingId: string;
  name: string;
  state: ToolPageState;
  row: ToolHealth | null;
  isAdvancedOpen: boolean;
  onToggleAdvanced: () => void;
}

/** The header row: name and state line on the left, Advanced on the right. */
export function FrameHead({
  headingId,
  name,
  state,
  row,
  isAdvancedOpen,
  onToggleAdvanced,
}: FrameHeadProps) {
  const line = stateLineOf(state, row);
  return (
    <header className={styles.head}>
      <div className={styles.title}>
        <h1 id={headingId} className={styles.h1}>
          {name}
        </h1>
        <p className={styles.stateLine}>
          {line.mark && (
            <span className={styles.mark}>
              <Mark shape={line.mark} />
            </span>
          )}
          {line.word && <strong>{line.word}</strong>}
          {line.words && (
            <span className={styles.words}>
              {line.word ? "· " : ""}
              {line.words}
            </span>
          )}
        </p>
      </div>
      <Button onClick={onToggleAdvanced} expanded={isAdvancedOpen}>
        {isAdvancedOpen ? "Hide advanced" : "Advanced"}
      </Button>
    </header>
  );
}
