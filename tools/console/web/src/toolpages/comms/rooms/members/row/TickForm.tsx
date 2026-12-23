// A row of checkboxes with a Save: a member's grants or a manager's powers. What you ticked
// stays through a failed save, also a partial one: the server works out what differs afresh
// on each Save, so Save again finishes the job.
import { useState } from "react";
import { alsoLines } from "../../../../../api/rooms";
import type { RoomsResult } from "../../../../../api/rooms";
import { ActionLine, look, useRoomAction } from "../../../../../rooms";
import { Button } from "../../../../../ui";

interface TickFormProps<T extends string> {
  legend: string;
  words: Record<T, string>;
  /** What the daemon says they have now. */
  current: readonly T[];
  saveLabel: string;
  offReason: string | null;
  save(next: T[]): Promise<RoomsResult<{ also: string[] | null }>>;
  /** What else a save changed, also one that stopped halfway. */
  onAlso(also: string[] | null): void;
  onSaved(): void;
  onClose(): void;
}

export function TickForm<T extends string>(props: TickFormProps<T>) {
  const { legend, words, current, saveLabel, offReason } = props;
  const options = Object.keys(words) as T[];
  const action = useRoomAction();
  // Null until you touch a box: an untouched form follows the daemon.
  const [picked, setPicked] = useState<readonly T[] | null>(null);
  const ticked = picked ?? current;
  // `saved` names what changed, removals too: it is never what the member now holds.
  const partly = (saved: readonly unknown[]) => {
    const names = options.filter((option) => saved.includes(option)).map((o) => words[o]);
    const changed = names.length ? ` Changed: ${names.join(", ")}.` : "";
    return `Only part of this was saved.${changed} Check their row, then Save again to finish.`;
  };
  const save = async () => {
    await action.run(
      async () => {
        const result = await props.save(options.filter((option) => ticked.includes(option)));
        if (result.kind === "done") props.onAlso(result.also);
        // A save that stopped halfway (refused or denied) carries `saved` and `also`.
        else if ("saved" in result.body || "also" in result.body)
          props.onAlso(alsoLines(result.body.also));
        return result;
      },
      { lead: "Not saved", done: "Saved", partly },
    );
    props.onSaved();
  };
  const toggle = (option: T, isOn: boolean) =>
    setPicked(isOn ? [...ticked, option] : ticked.filter((value) => value !== option));
  return (
    <fieldset className={look.buttons}>
      <legend className={look.hint}>{legend}</legend>
      {options.map((option) => (
        <label key={option} className={look.check}>
          <input
            type="checkbox"
            checked={ticked.includes(option)}
            disabled={action.isPending}
            onChange={(event) => toggle(option, event.target.checked)}
          />
          {words[option]}
        </label>
      ))}
      <Button
        offReason={offReason ?? undefined}
        pending={action.isPending}
        onClick={() => void save()}
      >
        {saveLabel}
      </Button>
      <Button onClick={props.onClose}>Close</Button>
      <ActionLine action={action} />
    </fieldset>
  );
}
