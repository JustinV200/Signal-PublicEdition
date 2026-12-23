// The name-clash step of the Import panel (ds2 3.2): the name is taken, so the user renames
// the import or, where the server allows it, replaces what holds the name.
import type { Clash } from "../../api";
import { Mark } from "../../ui";
import { renameProblem } from "./importModel";
import type { ClashPick, ClashWords } from "./importModel";
import styles from "./panels.module.css";

interface ClashChoiceProps {
  clash: Clash;
  words: ClashWords;
  renameField: string;
  pick: ClashPick | null;
  onRenameField: (name: string) => void;
  onPickRename: () => void;
  onPickReplace: () => void;
}

/** The clash block; Replace is disabled, with its reason in words, when the server won't allow it. */
export function ClashChoice(props: ClashChoiceProps) {
  const { clash, words, renameField, pick } = props;
  const problem = pick?.kind === "rename" ? renameProblem(renameField) : "";
  return (
    <div className={styles.clash} role="group" aria-label="Name taken">
      <span className={styles.headline}>{words.headline}</span>
      <div className={styles.renameRow}>
        <label className={styles.choice}>
          <input
            type="radio"
            name="skill-clash-pick"
            checked={pick?.kind === "rename"}
            onChange={props.onPickRename}
          />
          Rename to
        </label>
        <input
          className={styles.field}
          type="text"
          value={renameField}
          aria-label="New name"
          onFocus={props.onPickRename}
          onChange={(event) => props.onRenameField(event.target.value)}
        />
      </div>
      {problem && (
        <p className={styles.alert} role="alert">
          <Mark shape="cross" /> {problem}
        </p>
      )}
      <label className={styles.choice}>
        <input
          type="radio"
          name="skill-clash-pick"
          checked={pick?.kind === "replace"}
          disabled={!clash.canReplace}
          onChange={props.onPickReplace}
        />
        {words.replaceLabel}
      </label>
      {words.replaceOff && <span className={styles.hint}>{words.replaceOff}</span>}
    </div>
  );
}
