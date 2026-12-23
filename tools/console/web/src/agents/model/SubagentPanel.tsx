// A running subagent's model panel: why it runs on its model, then what its parent can be asked
// to do about it. A parent on a local model can't be asked.
import type { AgentNode, SubagentNode } from "../../api";
import { Button, Mark } from "../../ui";
import styles from "./model.module.css";
import { agentWords, CANT_MOVE_SUBAGENTS, readFailedWords } from "./modelWords";
import { focusPanel, PanelFrame } from "./PanelFrame";
import { SubagentForm } from "./SubagentForm";
import { useModelOptions } from "./useModelOptions";
import type { ModelOptions } from "./useModelOptions";

interface SubagentPanelProps {
  id: string;
  parent: AgentNode;
  sub: SubagentNode;
  onClose: () => void;
}

/** The panel under a subagent's row. */
export function SubagentPanel({ id, parent, sub, onClose }: SubagentPanelProps) {
  const name = agentWords(parent);
  // Read here, not in `Move`: the frame has to render again when the select appears, to focus it.
  const options = useModelOptions(parent.id, parent.model);
  const retry = () => {
    focusPanel(id);
    options.retry();
  };
  return (
    <PanelFrame id={id} who={sub.description || sub.kind} firstControl="select" onClose={onClose}>
      <div className={styles.why}>
        <h4>{sub.model ? `Why ${sub.modelLabel}` : "Which model"}</h4>
        <p>
          {sub.model
            ? `${name} chose it when it started this subagent.`
            : `${name} named none when it started this subagent.`}
        </p>
      </div>
      {parent.source === "local" ? (
        <p className={styles.line}>{CANT_MOVE_SUBAGENTS}</p>
      ) : (
        <Move parent={parent} sub={sub} {...options} retry={retry} />
      )}
    </PanelFrame>
  );
}

/** The form once the parent's menu is read. */
function Move(props: ModelOptions & { parent: AgentNode; sub: SubagentNode }) {
  const { parent, sub, menu, error, retry } = props;
  if (error) {
    return (
      <>
        <p className={styles.line} role="alert">
          <Mark shape="cross" /> {readFailedWords(error)}
        </p>
        <span className={styles.more}>
          <Button onClick={retry}>Try again</Button>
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
  return <SubagentForm parent={parent} sub={sub} menu={menu} />;
}
