// "When does the browser ask you first?": the three ask categories as switches, the ask patterns,
// how long an unanswered dialog waits, the chat sites where Enter sends without asking, and a
// pointer to the vault's own asks. Edits go to the draft only.
import { useStore } from "../../../../state";
import { Button, Select, Switch } from "../../../../ui";
import { EntryChips } from "./EntryChips";
import { Invariants } from "./Invariants";
import { PatternList } from "./PatternList";
import { CATEGORIES, withEntry, withGate, withoutEntry, withTimeout } from "./model/rulesModel";
import type { Category, Rules } from "./model/rulesModel";
import { canonicalOrigin, originProblem } from "./model/rulesProblems";
import styles from "./rules.module.css";

const ASK_NOTE =
  "On: Claude waits for your Allow in a dialog on this PC. Off: it goes ahead and the action is logged.";
const ORIGIN_NOTE =
  "Only Enter in a message box stops asking there. Words like Send, form buttons, Control+Enter and the Delete key still ask.";
const CATEGORY_WORDS: Record<Category, { label: string; summary: string }> = {
  purchase: {
    label: "Purchases",
    summary: "buy, pay, checkout, place an order, subscribe, donate, transfer, withdraw",
  },
  send: {
    label: "Sends",
    summary:
      "send, post, reply, comment, submit, turn in, share, upload, merge, commit; a form's submit button; Enter in a message box",
  },
  delete: { label: "Deletes", summary: "delete, remove, trash; the Delete key" },
};
const TIMEOUT_OPTIONS = [
  { value: "30", label: "30 s" },
  { value: "60", label: "1 minute" },
  { value: "120", label: "2 minutes" },
  { value: "300", label: "5 minutes" },
];

interface WhenToAskProps {
  idPrefix: string;
  draft: Rules;
  allowSecretFields: boolean;
  lockReason?: string;
  errors: Record<string, string>;
  onChange: (rules: Rules) => void;
}

/** The ask switches, patterns, wait, trusted chat sites and the always-on notes. */
export function WhenToAsk({
  idPrefix,
  draft,
  allowSecretFields,
  lockReason,
  errors,
  onChange,
}: WhenToAskProps) {
  const { dispatch } = useStore();
  return (
    <fieldset className={styles.fieldset}>
      <legend className={styles.legend}>When does the browser ask you first?</legend>
      <p className={styles.quiet}>{ASK_NOTE}</p>
      {CATEGORIES.map((category) => (
        <div key={category} className={styles.askRow}>
          <Switch
            label={CATEGORY_WORDS[category].label}
            isOn={draft.alwaysConfirm.includes(category)}
            disabledReason={lockReason}
            onChange={(isOn) => onChange(withGate(draft, category, isOn))}
          />
          <span>
            <strong>{CATEGORY_WORDS[category].label}</strong>
            <span className={styles.quiet}>{CATEGORY_WORDS[category].summary}</span>
          </span>
        </div>
      ))}
      {errors.always_confirm && <p className={styles.problem}>{errors.always_confirm}</p>}
      <PatternList
        idPrefix={idPrefix}
        patterns={draft.patterns}
        lockReason={lockReason}
        error={errors.patterns}
        onAdd={(pattern) => onChange(withEntry(draft, "patterns", pattern))}
        onRemove={(pattern) => onChange(withoutEntry(draft, "patterns", pattern))}
      />
      <div className={styles.addRow}>
        <label htmlFor="browser-timeout" className={styles.addLabel}>
          Unanswered dialogs count as Deny after
        </label>
        <Select
          id="browser-timeout"
          options={TIMEOUT_OPTIONS}
          value={String(draft.confirmTimeoutS)}
          missingWords="set in the file"
          disabledReason={lockReason}
          onChange={(seconds) => onChange(withTimeout(draft, Number(seconds)))}
        />
      </div>
      {errors.confirm_timeout_s && <p className={styles.problem}>{errors.confirm_timeout_s}</p>}
      <EntryChips
        id={`${idPrefix}-origins`}
        label="Enter sends without asking on"
        addLabel="Add a chat site"
        placeholder="https://chat.example.com"
        note={ORIGIN_NOTE}
        entries={draft.noConfirmOrigins}
        problemOf={originProblem}
        canonical={canonicalOrigin}
        lockReason={lockReason}
        error={errors.no_confirm_origins}
        onAdd={(origin) => onChange(withEntry(draft, "noConfirmOrigins", origin))}
        onRemove={(origin) => onChange(withoutEntry(draft, "noConfirmOrigins", origin))}
      />
      <p className={styles.quiet}>Each login's fill asks are set per login on the Vault page.</p>
      <Button onClick={() => dispatch({ type: "openTool", tool: "vault" })}>
        Open the Vault page
      </Button>
      <Invariants allowSecretFields={allowSecretFields} />
    </fieldset>
  );
}
