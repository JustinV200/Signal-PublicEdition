// The radios for who runs asks.
import { useId } from "react";
import type { ReactNode } from "react";
import type { Member } from "../../../../../api/rooms";
import { look } from "../../../../../rooms";
import { OWNER } from "./payer";
import type { PayerForm, PayerKind } from "./payer";
import { Listed, OnePc, OnlyThese } from "./payerPickers";

export interface PayerRadiosProps {
  form: PayerForm;
  /** null while the members can't be read: only the first radio can be picked. */
  members: Member[] | null;
  isOff: boolean;
  onPick(form: PayerForm): void;
}

const EMPTY: PayerForm = { kind: "asker", member: "", include: [], exclude: [] };

export function PayerRadios({ form, members, isOff, onPick }: PayerRadiosProps): ReactNode {
  const name = useId();
  const radio = (kind: PayerKind, label: string, next: PayerForm) => (
    <label className={look.choice}>
      <input
        type="radio"
        name={name}
        checked={form.kind === kind}
        disabled={isOff || (members === null && kind !== "asker")}
        onChange={() => onPick(next)}
      />
      <span>{label}</span>
    </label>
  );
  const picker = members && { form, members, isOff, onPick };
  return (
    <fieldset className={look.choices}>
      <legend>Who runs asks</legend>
      {radio("asker", "Each member runs their own asks", EMPTY)}
      {radio("one", "The owner's or one manager's PC runs every ask", {
        ...EMPTY,
        kind: "one",
        member: OWNER,
      })}
      {form.kind === "one" && picker && <OnePc {...picker} />}
      {radio("only", "Only these members", { ...EMPTY, kind: "only" })}
      {form.kind === "only" && picker && <OnlyThese {...picker} />}
      {form.kind === "except" && (
        <>
          {radio("except", "Everyone except these members", form)}
          <Listed keys={form.exclude} members={members ?? []} />
          {form.include.length > 0 && (
            <>
              <p className={look.hint}>And only out of these:</p>
              <Listed keys={form.include} members={members ?? []} />
            </>
          )}
        </>
      )}
    </fieldset>
  );
}
