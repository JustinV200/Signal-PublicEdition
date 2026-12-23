// The pickers under the payer radios. Members are drawn key first; a select can't hold
// SaidName, so its options put the role and the key before the name.
import type { Member } from "../../../../../api/rooms";
import { look, plainName, SaidName } from "../../../../../rooms";
import { inputClass } from "../../shared";
import { OWNER } from "./payer";
import type { PayerForm } from "./payer";

export interface PickerProps {
  form: PayerForm;
  members: Member[];
  isOff: boolean;
  onPick(form: PayerForm): void;
}

const said = (member: Member) => ({
  key: member.key,
  name: member.name ?? "",
  keyShort: member.keyShort,
  keyFull: member.keyFull,
});

function optionWords(member: Member): string {
  const role = member.role === "owner" ? "Owner" : "Manager";
  const name = member.name ? ` ${plainName(member.name)}` : "";
  return `${role} · ${member.keyShort}${name}`;
}

/** Whose one PC runs every ask: the owner or a manager. */
export function OnePc({ form, members, isOff, onPick }: PickerProps) {
  const runners = members.filter((member) => member.role === "owner" || member.role === "manager");
  const value = (key: string) =>
    members.some((member) => member.key === key && member.role === "owner") ? OWNER : key;
  const isListed = runners.some((member) => value(member.key) === value(form.member));
  return (
    <select
      className={inputClass}
      aria-label="Whose PC runs every ask"
      value={isListed ? value(form.member) : ""}
      disabled={isOff}
      onChange={(event) => onPick({ ...form, member: event.target.value })}
    >
      {!isListed && <option value="">someone who can&apos;t run asks now</option>}
      {runners.map((member) => (
        <option key={member.key} value={value(member.key)}>
          {optionWords(member)}
        </option>
      ))}
    </select>
  );
}

/** The ticks for `Only these members`. */
export function OnlyThese({ form, members, isOff, onPick }: PickerProps) {
  const gone = form.include.filter((key) => !members.some((member) => member.key === key)).length;
  const tick = (key: string) =>
    form.include.includes(key)
      ? form.include.filter((item) => item !== key)
      : [...form.include, key];
  return (
    <div className={look.field}>
      {members.map((member) => (
        <label key={member.key} className={look.check}>
          <input
            type="checkbox"
            checked={form.include.includes(member.key)}
            disabled={isOff}
            onChange={() => onPick({ ...form, include: tick(member.key) })}
          />
          <SaidName who={said(member)} />
        </label>
      ))}
      <p className={look.hint}>Everyone else&apos;s asks go to one of them.</p>
      {gone > 0 && (
        <p className={look.hint}>Saved picks no longer in the room: {gone}. Saving drops them.</p>
      )}
    </div>
  );
}

/** The people in `keys` who are members. */
export function Listed({ keys, members }: { keys: string[]; members: Member[] }) {
  return (
    <span className={look.buttons}>
      {members
        .filter((member) => keys.includes(member.key))
        .map((member) => (
          <SaidName key={member.key} who={said(member)} />
        ))}
    </span>
  );
}
