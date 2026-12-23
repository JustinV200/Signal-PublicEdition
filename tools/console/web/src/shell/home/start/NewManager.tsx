// `New manager` in Home's tree header, and the form it opens under the header. PC only: the
// server refuses these routes anywhere else, and the phone's app never draws this.
import { findAgent, useStore } from "../../../state";
import { Button } from "../../../ui";
import styles from "./start.module.css";
import { StartForm } from "./StartForm";
import { StartStatus } from "./StartStatus";
import type { StartView } from "./startStore";
import { HEAD, INTRO, PRIVATE_HEAD, PRIVATE_HEAD_INTRO } from "./startWords";
import { startStore, useOwnerStart, useStartRepos } from "./useOwnerStart";

export interface NewManagerProps {
  /** Shows the new manager; only called once the tree lists it. */
  onOpen: (agent: string) => void;
}

/** The open form. `data-new-manager` gives it room in Home's and the tree header's styles. */
function StartPanel({ view, onOpen }: NewManagerProps & { view: StartView }) {
  const { state, dispatch } = useStore();
  const repos = useStartRepos();
  const { draft, phase } = view;
  const isListed = phase.name === "started" && findAgent(state.agents.tree, phase.agent) !== null;
  const head = draft.isPrivate ? PRIVATE_HEAD : HEAD;
  return (
    <section className={styles.panel} aria-label={head} data-new-manager>
      <h3 className={styles.head}>{head}</h3>
      <p className={styles.hint}>{draft.isPrivate ? PRIVATE_HEAD_INTRO : INTRO}</p>
      {phase.name !== "started" && (
        <StartForm
          draft={draft}
          phase={phase.name}
          repos={repos}
          onEdit={startStore.edit}
          onStart={() => startStore.press(() => dispatch({ type: "auth", auth: "out" }))}
        />
      )}
      <StartStatus
        phase={phase}
        isListed={isListed}
        onStop={startStore.stopChecking}
        onOpen={onOpen}
        onStartAnother={startStore.startAnother}
      />
    </section>
  );
}

export function NewManager({ onOpen }: NewManagerProps) {
  const view = useOwnerStart();
  return (
    <>
      <Button expanded={view.isOpen} onClick={startStore.toggle}>
        New manager
      </Button>
      {view.isOpen && <StartPanel view={view} onOpen={onOpen} />}
    </>
  );
}
