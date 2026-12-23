// Who runs asks: a draft of the radios, saved with `was`, the payer the page was showing, so a
// stale window changes nothing.
import { changeSetting } from "../../../../../api/rooms";
import type { Payer } from "../../../../../api/rooms";
import { look, refreshRoom, useRoomPart } from "../../../../../rooms";
import { AlsoNotes } from "../../members/AlsoNotes";
import { knownOf, knownPart, NotKnown, SaveRow, useDraft } from "../form";
import type { Known } from "../form";
import type { SectionProps } from "../parts";
import { useSave } from "../room/useSave";
import {
  formOf,
  nowWords,
  payerProblem,
  payerWords,
  picksYou,
  samePayer,
  selfWords,
  toPayer,
} from "./payer";
import type { PayerForm } from "./payer";
import { PayerRadios } from "./PayerRadios";

/** The saved payer. Null is a real value here: nobody has chosen one. */
function knownPayer(settings: SectionProps["settings"]): Known<Payer | null> {
  const part = knownPart(settings);
  if (part.kind !== "known") return part;
  if (part.value.unchecked.includes("payer")) return { kind: "failed" };
  return { kind: "known", value: part.value.payer };
}

export function PayerChoice({ room, settings, denied }: SectionProps & { denied: string | null }) {
  const saved = knownPayer(settings);
  const known: Known<PayerForm> =
    saved.kind === "known" ? { kind: "known", value: formOf(saved.value) } : saved;
  const draft = useDraft(`${room.id}:payer`, known, samePayer);
  const { action, also, save } = useSave(room.id, "Who runs asks");
  const membersPart = useRoomPart(room.id, "members");
  const members = membersPart.error ? null : (membersPart.data?.members ?? null);
  const keys = (members ?? []).map((member) => member.key);
  const runners = (members ?? [])
    .filter((member) => member.role === "owner" || member.role === "manager")
    .map((member) => (member.role === "owner" ? "owner" : member.key));
  const form = draft.value;
  const access = knownOf(settings, "access");
  const runs = access.kind === "known" ? access.value : undefined;
  const problem = form ? payerProblem(form, keys, runners) : null;
  return (
    <div className={look.field}>
      <NotKnown known={known} what="who pays" onRetry={() => refreshRoom(room.id)} />
      {saved.kind === "known" && form && (
        <>
          {membersPart.error && (
            <p className={look.line} role="status">
              ? Couldn&apos;t load the members, so only the first choice can be picked.
            </p>
          )}
          <PayerRadios
            form={form}
            members={members}
            // Also while saving: a save that works drops the draft, and a new pick with it.
            isOff={denied !== null || action.isPending}
            onPick={draft.set}
          />
          {saved.value === null && <p className={look.hint}>Nobody has changed this.</p>}
          {picksYou(form, room.you.key, room.you.role === "owner") && (
            <p className={look.line}>{draft.isTouched ? `! ${selfWords(runs)}` : nowWords(runs)}</p>
          )}
        </>
      )}
      <SaveRow
        draft={draft}
        known={known}
        reason={denied ?? (draft.isTouched ? problem : null)}
        action={action}
        words={payerWords}
        onSave={() => {
          if (!form || saved.kind !== "known") return;
          const change = {
            key: "payer" as const,
            value: toPayer(form, keys),
            was: saved.value,
          };
          void save(() => changeSetting(room.id, change), draft.discard);
        }}
      />
      <AlsoNotes notes={also.notes} dismiss={also.dismiss} />
    </div>
  );
}
