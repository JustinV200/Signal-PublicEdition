// Who runs asks, as the radios hold it and as the daemon takes it (agent/rules/payer.py). Pure.
import type { Payer, RoomAccess } from "../../../../../api/rooms";

/** `one`: the owner's or one manager's PC. `except` can only be kept, never made here. */
export type PayerKind = "asker" | "one" | "only" | "except";

export interface PayerForm {
  kind: PayerKind;
  /** For `one`: a member's key, or OWNER. "" for the other kinds. */
  member: string;
  include: string[];
  exclude: string[];
}

export const OWNER = "owner";

/** The radios for a saved payer; null (nobody chose) is each member running their own. */
export function formOf(payer: Payer | null): PayerForm {
  const form: PayerForm = { kind: "asker", member: "", include: [], exclude: [] };
  if (!payer) return form;
  if (payer.runsOn === "owner") return { ...form, kind: "one", member: OWNER };
  if (payer.runsOn === "member") return { ...form, kind: "one", member: payer.member ?? "" };
  const { include, exclude } = payer;
  if (exclude.length > 0) return { ...form, kind: "except", include, exclude };
  return include.length > 0 ? { ...form, kind: "only", include } : form;
}

const sameList = (a: readonly string[], b: readonly string[]) =>
  a.length === b.length && a.every((item) => b.includes(item));

export function samePayer(a: PayerForm, b: PayerForm): boolean {
  return (
    a.kind === b.kind &&
    a.member === b.member &&
    sameList(a.include, b.include) &&
    sameList(a.exclude, b.exclude)
  );
}

/** What to send. Ticks of people who are no longer members are dropped: they'd be refused. */
export function toPayer(form: PayerForm, members: readonly string[]): Payer {
  const base: Payer = { runsOn: "asker", member: null, include: [], exclude: [] };
  if (form.kind === "one") {
    return form.member === OWNER
      ? { ...base, runsOn: "owner" }
      : { ...base, runsOn: "member", member: form.member };
  }
  if (form.kind === "asker") return base;
  return {
    ...base,
    include: form.include.filter((key) => members.includes(key)),
    exclude: form.exclude,
  };
}

/** Why this choice can't be saved; null when it can. `runners`: who may be the one PC. */
export function payerProblem(
  form: PayerForm,
  members: readonly string[],
  runners: readonly string[],
): string | null {
  if (form.kind === "one" && !runners.includes(form.member)) return "pick who runs them";
  if (form.kind === "only" && !form.include.some((key) => members.includes(key)))
    return "pick at least one";
  return null;
}

/** Whether this choice names your own PC to run asks. */
export function picksYou(form: PayerForm, you: string, isOwner: boolean): boolean {
  if (form.kind === "one") return form.member === you || (isOwner && form.member === OWNER);
  return form.kind === "only" && form.include.includes(you);
}

/** What this PC has chosen and does now about other members' asks; undefined: not known. */
export type Runs = Pick<RoomAccess, "contribute" | "contributing"> | undefined;

/** How things stand, for a saved choice that names you and no edit. */
export function nowWords(runs: Runs): string {
  if (runs?.contributing === true) return "This PC runs other members' asks, on your Claude plan.";
  if (runs?.contributing === false) return "This PC doesn't run other members' asks now.";
  return "? Couldn't check whether this PC runs other members' asks.";
}

/**
 * What saving a choice of your own PC does besides. Signing a payer yourself counts as agreeing
 * to run others' asks, unless you chose about that already (`contribute`).
 */
export function selfWords(runs: Runs): string {
  const quiet = "Saving this usually opens no dialog";
  const plan = "other members' asks on your Claude plan";
  if (runs?.contribute === false)
    return `${quiet}. This PC is set not to run other members' asks, and this doesn't change that.`;
  if (runs?.contributing === true) return `${quiet}. This PC already runs ${plan}.`;
  if (runs?.contribute === true) return `${quiet}, and it makes this PC run ${plan}.`;
  const also = runs?.contribute === null ? "it also lets" : "it can also let";
  return `${quiet}, and ${also} this PC run ${plan}.`;
}

/** The choice in words that name nobody, for the line that says it changed. */
export function payerWords(form: PayerForm): string {
  return {
    asker: "each member runs their own asks",
    one: "one PC runs every ask",
    only: "only some members run asks",
    except: "everyone except some members runs asks",
  }[form.kind];
}
