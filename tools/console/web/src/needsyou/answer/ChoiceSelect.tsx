// A Select with Send for a wait with 5-6 choices (fewer get a button each). Part of the
// shared AnswerControls.
import { useState } from "react";
import { Button, Select } from "../../ui";

export interface ChoiceSelectProps {
  refName: string;
  options: readonly string[];
  isPending: boolean;
  onAnswer: (value: string) => void;
}

/** The Select (first option picked) and its Send button. */
export function ChoiceSelect({ refName, options, isPending, onAnswer }: ChoiceSelectProps) {
  const [picked, setPicked] = useState(options[0]);
  const id = `needs-${refName}-pick`;
  return (
    <>
      <label htmlFor={id}>Pick</label>
      <Select
        id={id}
        options={options.map((option) => ({ value: option, label: option }))}
        value={picked}
        onChange={setPicked}
      />
      <Button primary pending={isPending} onClick={() => onAnswer(picked)}>
        <>
          Send<span className="sr-only"> answer to {refName}</span>
        </>
      </Button>
    </>
  );
}
