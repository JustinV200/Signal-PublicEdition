// The room's name: a draft with its own Save. The daemon keeps the folder's old name.
import { useId } from "react";
import { changeSetting } from "../../../../../api/rooms";
import { look, plainName, refreshRoom } from "../../../../../rooms";
import { AlsoNotes } from "../../members/AlsoNotes";
import { inputClass } from "../../shared";
import { knownPart, NotKnown, SaveRow, useDraft } from "../form";
import type { SectionProps } from "../parts";
import { useSave } from "./useSave";

/** The daemon's limit on a room's name, in characters. */
const NAME_MAX = 64;

function nameProblem(name: string): string | null {
  if (!name.trim()) return "the name can't be blank";
  return [...name.trim()].length > NAME_MAX ? `at most ${NAME_MAX} characters` : null;
}

export function RoomNameForm({ room, settings, blockedWhy }: SectionProps) {
  const id = useId();
  const known = knownPart(settings, (data) => data.name);
  const draft = useDraft(`${room.id}:name`, known);
  const { action, also, save } = useSave(room.id, "Rename");
  const denied =
    blockedWhy ?? (room.you.canAct.settings ? null : "Owner, managers or settings grant only");
  return (
    <div className={look.field}>
      <NotKnown known={known} what="the room's name" onRetry={() => refreshRoom(room.id)} />
      {draft.value !== undefined && known.kind === "known" && (
        <>
          <label htmlFor={id}>Name</label>
          <input
            id={id}
            className={inputClass}
            value={draft.value}
            // Also while saving: a save that works drops the draft, and this would go with it.
            readOnly={denied !== null || action.isPending}
            onChange={(event) => draft.set(event.target.value)}
          />
          <p className={look.hint}>Only the name changes; the folder stays as it is.</p>
        </>
      )}
      {denied && <p className={look.reason}>{denied}</p>}
      <SaveRow
        draft={draft}
        known={known}
        reason={denied ?? nameProblem(draft.value ?? "")}
        action={action}
        words={(name) => plainName(name)}
        onSave={() => {
          const value = (draft.value ?? "").trim();
          void save(() => changeSetting(room.id, { key: "name", value }), draft.discard);
        }}
      />
      <AlsoNotes notes={also.notes} dismiss={also.dismiss} />
    </div>
  );
}
