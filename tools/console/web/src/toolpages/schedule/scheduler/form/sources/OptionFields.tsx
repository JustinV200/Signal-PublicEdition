// A tool's action options as boxes (u13b plan 3.1): a switch for a yes/no, a number box, a select
// or a text box. Values are text in `draft.options` and turned back by type on Save
// (`saveForRow.ts`). No tool offers options today; this stays as small as the contract allows.
import { Select, Switch } from "../../../../../ui";
import type { ToolOption } from "../../data/types";
import { Field, fieldAria } from "../Field";
import type { SectionProps } from "../Field";
import styles from "../form.module.css";

/** The one box for `option`. */
function OptionBox({ option, draft, set, errors }: SectionProps & { option: ToolOption }) {
  const id = `sched-opt-${option.name}`;
  const text = draft.options[option.name] ?? String(option.value);
  const put = (value: string) => set({ options: { ...draft.options, [option.name]: value } });
  const aria = fieldAria(id, errors.options, false);
  if (option.type === "bool")
    return (
      <Switch
        label={option.label}
        isOn={text === "true"}
        onChange={(on) => put(String(on))}
        {...aria}
      />
    );
  if (option.type === "choice")
    return (
      <Select
        id={id}
        options={(option.choices ?? [text]).map((choice) => ({ value: choice, label: choice }))}
        value={text}
        onChange={put}
        {...aria}
      />
    );
  return (
    <input
      id={id}
      type={option.type === "int" ? "number" : "text"}
      min={option.min}
      max={option.max}
      maxLength={option.maxChars}
      className={option.type === "int" ? styles.number : `${styles.input} ${styles.wide}`}
      value={text}
      onChange={(event) => put(event.target.value)}
      {...aria}
    />
  );
}

/** One field per option the tool offers. */
export function OptionFields({ options, ...section }: SectionProps & { options: ToolOption[] }) {
  return (
    <>
      {options.map((option) => (
        <Field
          key={option.name}
          id={`sched-opt-${option.name}`}
          label={option.label}
          isGroup={option.type === "bool"}
          error={section.errors.options}
        >
          <OptionBox option={option} {...section} />
        </Field>
      ))}
    </>
  );
}
