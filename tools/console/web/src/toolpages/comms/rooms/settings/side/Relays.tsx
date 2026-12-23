// This PC's relay list, for every room and DM. A draft with its own Save.
import { useId } from "react";
import { setRoomsSettings } from "../../../../../api/rooms";
import type { RoomsSettings } from "../../../../../api/rooms";
import { look, useRoomAction } from "../../../../../rooms";
import type { PartView } from "../../../../../rooms";
import { Select } from "../../../../../ui";
import { inputClass } from "../../shared";
import { knownPart, SaveRow, useDraft } from "../form";
import { RELAY_MODE_WORDS, relayForm, relayProblem, sameForm, toRelays } from "./relayDraft";
import type { RelayMode } from "./relayDraft";
import { noteRelaysSaved, RELAYS_ID } from "./saved";

const OPTIONS = (Object.keys(RELAY_MODE_WORDS) as RelayMode[]).map((value) => ({
  value,
  label: RELAY_MODE_WORDS[value],
}));

export function Relays({ view, reread }: { view: PartView<RoomsSettings>; reread(): void }) {
  const modeId = useId();
  const listId = useId();
  const known = knownPart(view, (data) => relayForm(data.relays));
  const draft = useDraft("this-pc:relays", known, sameForm);
  const action = useRoomAction();
  const form = draft.value;
  const save = async () => {
    if (!form) return;
    const relays = toRelays(form);
    const options = { lead: "Not saved", done: "Saved." };
    if (await action.run(() => setRoomsSettings({ relays }), options)) draft.discard();
    reread();
    noteRelaysSaved();
  };
  return (
    <section className={look.field}>
      <h4 id={RELAYS_ID} tabIndex={-1} className={look.eyebrow}>
        RELAYS
      </h4>
      {known.kind === "known" && form && (
        <>
          <label htmlFor={modeId}>Relays</label>
          <Select
            id={modeId}
            options={OPTIONS}
            value={form.mode}
            disabledReason={action.isPending ? "saving" : undefined}
            onChange={(mode) => draft.set({ ...form, mode: mode as RelayMode })}
          />
          {form.mode !== "public" && (
            <>
              <label htmlFor={listId}>Relay addresses, one per line</label>
              <textarea
                id={listId}
                className={inputClass}
                rows={3}
                value={form.text}
                // A save that works drops the draft, so nothing is typed meanwhile.
                readOnly={action.isPending}
                onChange={(event) => draft.set({ ...form, text: event.target.value })}
              />
            </>
          )}
          {form.mode === "custom" && (
            <p className={look.hint}>
              If none of them works, members you can&apos;t reach directly can&apos;t sync.
            </p>
          )}
          {known.value.mode !== "public" && !known.value.text && (
            <p className={look.line}>! No relay addresses are saved for this mode.</p>
          )}
          <p className={look.hint}>
            Applies to every room and DM on this PC. The Lobby ignores it.
          </p>
        </>
      )}
      <SaveRow
        draft={draft}
        known={known}
        reason={form ? relayProblem(form) : null}
        action={action}
        words={(value) => RELAY_MODE_WORDS[value.mode]}
        onSave={() => void save()}
      />
    </section>
  );
}
