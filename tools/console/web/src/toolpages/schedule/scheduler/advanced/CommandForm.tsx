// The small form under the list (ds7 6): Name, Tool (a Select of the scheduler's own tool CLIs,
// never a free command), Arguments (space-separated, passed as-is, no shell), then Add (Save
// when editing) and Cancel. A name that fails the pattern or is taken reads its words under the
// field and the draft doesn't change. The scheduler's loader still decides on Save list.
import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { Button, Mark, Select } from "../../../../ui";
import { argvOf, NAME_PATTERN } from "./commandsModel";
import type { CommandEntry } from "./commandsModel";
import styles from "./advanced.module.css";

const NAME_WORDS = "Use lowercase letters, digits, - or _ (up to 40).";
const TAKEN_WORDS = "A command with that name is already in the list.";
const TOOL_WORDS = "Pick a tool.";

interface CommandFormProps {
  /** The entry being edited; absent for Add. */
  entry?: CommandEntry;
  toolClis: readonly string[];
  /** Names already in the draft, without the one being edited. */
  takenNames: ReadonlySet<string>;
  onSubmit: (name: string, argv: string[]) => void;
  onCancel: () => void;
  /** Why Add or Save is off (the dialog is up); undefined when it's on. */
  lockReason?: string;
}

interface Aria {
  "aria-describedby"?: string;
  "aria-invalid"?: true;
}

interface FormFieldProps {
  id: string;
  label: string;
  hint?: string;
  error?: string;
  children: (aria: Aria) => ReactNode;
}

/** A field's label, control, hint and error, wired with `aria-describedby`. */
function FormField({ id, label, hint, error, children }: FormFieldProps) {
  const ids = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ");
  const aria: Aria = {
    ...(ids ? { "aria-describedby": ids } : {}),
    ...(error ? { "aria-invalid": true as const } : {}),
  };
  return (
    <div className={styles.field}>
      <label htmlFor={id}>{label}</label>
      {children(aria)}
      {hint && (
        <span id={`${id}-hint`} className={styles.quiet}>
          {hint}
        </span>
      )}
      {error && (
        <span id={`${id}-error`} className={styles.fieldError}>
          <Mark shape="cross" />
          {error}
        </span>
      )}
    </div>
  );
}

/** Add or edit one command. */
export function CommandForm({
  entry,
  toolClis,
  takenNames,
  onSubmit,
  onCancel,
  lockReason,
}: CommandFormProps) {
  const [name, setName] = useState(entry?.name ?? "");
  const [tool, setTool] = useState(entry && toolClis.includes(entry.argv[0]) ? entry.argv[0] : "");
  const [args, setArgs] = useState(entry?.argv.slice(1).join(" ") ?? "");
  const [errors, setErrors] = useState<{ name?: string; tool?: string }>({});
  const nameRef = useRef<HTMLInputElement>(null);
  useEffect(() => nameRef.current?.focus(), []);

  // Typing in a field takes its own refusal away (the others stay until the next Add or Save).
  const clearError = (field: "name" | "tool") =>
    setErrors((current) => ({ ...current, [field]: undefined }));

  const submit = () => {
    const next: { name?: string; tool?: string } = {};
    if (!NAME_PATTERN.test(name)) next.name = NAME_WORDS;
    else if (takenNames.has(name)) next.name = TAKEN_WORDS;
    if (!tool) next.tool = TOOL_WORDS;
    setErrors(next);
    if (!next.name && !next.tool) onSubmit(name, argvOf(tool, args));
  };

  return (
    <div
      className={styles.form}
      role="group"
      aria-label={entry ? `Edit ${entry.name}` : "Add a command"}
    >
      <FormField
        id="sched-cmd-name"
        label="Name"
        hint="lowercase letters, digits, - or _"
        error={errors.name}
      >
        {(aria) => (
          <input
            id="sched-cmd-name"
            ref={nameRef}
            value={name}
            {...aria}
            onChange={(event) => {
              setName(event.target.value);
              clearError("name");
            }}
          />
        )}
      </FormField>
      <FormField id="sched-cmd-tool" label="Tool" error={errors.tool}>
        {(aria) => (
          <Select
            id="sched-cmd-tool"
            options={[
              { value: "", label: "Pick a tool" },
              ...toolClis.map((cli) => ({ value: cli, label: cli })),
            ]}
            value={tool}
            {...aria}
            onChange={(value) => {
              setTool(value);
              clearError("tool");
            }}
          />
        )}
      </FormField>
      <FormField
        id="sched-cmd-args"
        label="Arguments"
        hint="space-separated, passed as-is, no shell"
      >
        {(aria) => (
          <input
            id="sched-cmd-args"
            value={args}
            {...aria}
            onChange={(event) => setArgs(event.target.value)}
          />
        )}
      </FormField>
      <span className={styles.buttons}>
        <Button primary quietReason={lockReason} onClick={submit}>
          {entry ? "Save" : "Add"}
        </Button>
        <Button onClick={onCancel}>Cancel</Button>
      </span>
    </div>
  );
}
