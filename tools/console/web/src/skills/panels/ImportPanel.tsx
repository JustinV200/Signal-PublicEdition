// The Import panel (ds2 3.1): a folder or a git URL, one Review button, a refusal as one
// alert line, and the name-clash step when the name is taken.
import type { CatalogSkill } from "../../api";
import { Button, Mark } from "../../ui";
import { ClashChoice } from "./ClashChoice";
import {
  clashWords,
  importHint,
  importPlaceholder,
  reviewLabel,
  workingWords,
} from "./importModel";
import type { ImportKind } from "./importModel";
import styles from "./panels.module.css";
import { canSubmit } from "./useImport";
import type { useImport } from "./useImport";

const KINDS: { kind: ImportKind; label: string }[] = [
  { kind: "folder", label: "From a folder on this PC" },
  { kind: "git", label: "From a git URL" },
];
const NEEDS_SOURCE = "type a path or URL first";
const NEEDS_PICK = "pick a new name or Replace first";

interface ImportPanelProps {
  imp: ReturnType<typeof useImport>;
  catalog: readonly CatalogSkill[];
  onCancel: () => void;
}

/** The import form. */
export function ImportPanel({ imp, catalog, onCancel }: ImportPanelProps) {
  const { state } = imp;
  const isReady = canSubmit(state);
  const quietReason = state.where.trim() ? NEEDS_PICK : NEEDS_SOURCE;
  return (
    <div className={`panel ${styles.panel} anim-view`}>
      <h3 className={styles.title}>
        Import a skill
        {state.isBusy && <span className={styles.working}> · {workingWords(state.kind)}</span>}
      </h3>
      <div className={styles.radios} role="radiogroup" aria-label="Where from">
        {KINDS.map(({ kind, label }) => (
          <label key={kind}>
            <input
              type="radio"
              name="skill-import-kind"
              checked={state.kind === kind}
              onChange={() => imp.setKind(kind)}
            />
            {label}
          </label>
        ))}
      </div>
      <input
        className={styles.field}
        type="text"
        value={state.where}
        placeholder={importPlaceholder(state.kind)}
        aria-label="Folder path or git URL"
        onChange={(event) => imp.setWhere(event.target.value)}
        onKeyDown={(event) => event.key === "Enter" && imp.submit()}
      />
      <p className={styles.hint}>{importHint(state.kind)}</p>
      {state.clash && (
        <ClashChoice
          clash={state.clash.clash}
          words={clashWords(state.clash.clash, catalog, state.clash.reason)}
          renameField={state.renameField}
          pick={state.pick}
          onRenameField={imp.setRenameField}
          onPickRename={imp.pickRename}
          onPickReplace={imp.pickReplace}
        />
      )}
      {state.error && (
        <p className={styles.alert} role="alert">
          <Mark shape="cross" /> {state.error}
        </p>
      )}
      <div className={styles.buttons}>
        <Button
          primary
          awaitsInput={!isReady && !state.isBusy}
          quietReason={isReady || state.isBusy ? undefined : quietReason}
          pending={state.isBusy}
          onClick={imp.submit}
        >
          {reviewLabel(state.pick)}
        </Button>
        <Button onClick={onCancel}>Cancel</Button>
      </div>
    </div>
  );
}
