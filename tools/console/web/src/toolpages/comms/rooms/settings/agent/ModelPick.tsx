// The room agent's model. It can be changed but never set back to the default: the daemon takes
// only text.
import { useId } from "react";
import { changeSetting } from "../../../../../api/rooms";
import { ceilingHiddenWords, modelSelectOptions } from "../../../../../models";
import { look, refreshRoom } from "../../../../../rooms";
import { useStore } from "../../../../../state";
import { Select } from "../../../../../ui";
import { AlsoNotes } from "../../members/AlsoNotes";
import { knownPart, NotKnown, SaveRow, useDraft } from "../form";
import type { SectionProps } from "../parts";
import { useSave } from "../room/useSave";

/** The aliases a room's agent may be set to. */
const ROOM_MODELS = ["sonnet", "opus", "haiku"];
const NOT_CHOSEN = "Not chosen: each PC uses its default";

export function ModelPick({ room, settings, denied }: SectionProps & { denied: string | null }) {
  const id = useId();
  const ceiling = useStore().state.server?.models?.agents?.ceiling ?? null;
  const known = knownPart(settings, (data) => data.model);
  const draft = useDraft(`${room.id}:model`, known);
  const { action, also, save } = useSave(room.id, "Model");
  const { options, hidden } = modelSelectOptions(ROOM_MODELS, null, ceiling);
  const hiddenWords = ceilingHiddenWords(ceiling, hidden);
  return (
    <div className={look.field}>
      <NotKnown known={known} what="the room's model" onRetry={() => refreshRoom(room.id)} />
      {known.kind === "known" && (
        <>
          <label htmlFor={id}>Model</label>
          <Select
            id={id}
            options={options}
            value={draft.value ?? ""}
            emptyLabel={NOT_CHOSEN}
            missingWords="current"
            disabledReason={denied ?? (action.isPending ? "saving" : undefined)}
            onChange={draft.set}
          />
          {hiddenWords && <p className={look.hint}>{hiddenWords}</p>}
        </>
      )}
      <SaveRow
        draft={draft}
        known={known}
        reason={denied}
        action={action}
        words={(model) => model ?? "not chosen"}
        onSave={() => {
          const value = draft.value;
          if (value)
            void save(() => changeSetting(room.id, { key: "model", value }), draft.discard);
        }}
      />
      <AlsoNotes notes={also.notes} dismiss={also.dismiss} />
    </div>
  );
}
