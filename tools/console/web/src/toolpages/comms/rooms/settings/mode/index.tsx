// The room's mode, what changing it does, and who has opted in. Only the owner changes it, and
// the desktop dialog asks every time.
import { useRef } from "react";
import { setRoomMode } from "../../../../../api/rooms";
import { look, MODE_NAMES, refreshRoom } from "../../../../../rooms";
import { AlsoNotes } from "../../members/AlsoNotes";
import { useAskedFocus } from "../../members/useAskedFocus";
import { ModeChoices } from "../../shared";
import { knownPart, NotKnown, READY, SaveRow, useDraft } from "../form";
import type { SectionProps } from "../parts";
import { useSave } from "../room/useSave";
import { changeWords } from "./modeWords";
import { OptInList } from "./OptInList";

export function ModeSection({ room, settings, blockedWhy, ownerBlockedWhy }: SectionProps) {
  const ref = useRef<HTMLDivElement>(null);
  useAskedFocus(room.id, "mode", ref);
  const known = knownPart(settings, (data) => data.mode);
  // If someone else changes the mode meanwhile, the draft asks again before anything is saved.
  const draft = useDraft(`${room.id}:mode`, known);
  const { action, also, save } = useSave(room.id, "Change mode");
  const denied =
    ownerBlockedWhy ??
    blockedWhy ??
    (room.you.canAct.mode ? null : "Only the owner changes the mode");
  return (
    <div ref={ref} tabIndex={-1} className={look.field}>
      <NotKnown known={known} what="the room's mode" onRetry={() => refreshRoom(room.id)} />
      {known.kind === "known" && draft.value !== undefined && (
        <>
          <ModeChoices
            value={draft.value}
            current={known.value}
            // Also while saving: a save that works drops the draft, and a new pick with it.
            offReason={denied ?? (action.isPending ? "saving" : undefined)}
            onChange={draft.set}
          />
          {changeWords(known.value, draft.value, READY.optIn).map((words) => (
            <p key={words} className={look.hint}>
              {words}
            </p>
          ))}
        </>
      )}
      <SaveRow
        draft={draft}
        known={known}
        reason={denied}
        action={action}
        words={(mode) => MODE_NAMES[mode]}
        usesDialog
        onSave={() => {
          const mode = draft.value;
          if (mode) void save(() => setRoomMode(room.id, mode), draft.discard);
        }}
      />
      <AlsoNotes notes={also.notes} dismiss={also.dismiss} />
      <OptInList room={room.id} />
    </div>
  );
}
