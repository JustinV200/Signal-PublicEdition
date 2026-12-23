// The checklist of this PC's tools the room agent may use. Ticks are a pending change on top
// of the saved set; only `Save tools` writes, and its words say what it adds and removes.
import { look } from "../../../../../rooms";
import { Button } from "../../../../../ui";
import { NO_CHANGE, settled, shownList, toggled } from "../form";
import type { ChangeSet } from "../form";
import { ListState, Pending } from "./PickNotes";
import { isQuiet, MAX_PICKS, NO_TOOLS, pickRows } from "./picks";
import type { PickRow } from "./picks";
import { SaveOutcome } from "./SaveOutcome";
import { pickDrafts, useSavePicks } from "./useSavePicks";
import { useRoomTools } from "./useRoomTools";

export interface ToolPicksProps {
  room: string;
  saved: string[];
  isFullAuto: boolean;
  /** Why nothing can be added now; null when it can. */
  blockedWhy: string | null;
}

function Row(props: { row: PickRow; isOn: boolean; isOff: boolean; toggle(): void }) {
  const { row, isOn, isOff, toggle } = props;
  return (
    <li>
      <label className={look.check}>
        <input type="checkbox" checked={isOn} disabled={isOff} onChange={toggle} />
        <bdi dir="ltr">{row.label}</bdi>
      </label>
      {row.note && <div className={look.hint}>{row.note}</div>}
    </li>
  );
}

/** Why Save can't be pressed; null when it can. */
function whyNot(change: ChangeSet, count: number, blockedWhy: string | null): string | null {
  if (change.add.length + change.remove.length === 0) return "nothing changed";
  if (change.add.length > 0 && blockedWhy) return blockedWhy;
  return count > MAX_PICKS ? `at most ${MAX_PICKS}` : null;
}

export function ToolPicks({ room, saved, isFullAuto, blockedWhy }: ToolPicksProps) {
  const tools = useRoomTools();
  const change = settled(pickDrafts.use(room) ?? NO_CHANGE, saved);
  const shown = shownList(saved, change);
  const saving = useSavePicks(room);
  const isSaving = saving.removal.isPending || saving.addition.isPending;
  const isTouched = change.add.length + change.remove.length > 0;
  const why = whyNot(change, shown.length, blockedWhy);
  return (
    <>
      {isFullAuto && (
        <p className={look.line}>Full auto is on, so these picks don&apos;t limit anything.</p>
      )}
      <ListState isFailed={tools.isFailed} isRead={Boolean(tools.value)} retry={tools.retry} />
      <ul className={look.plainList}>
        {pickRows(tools.value, [...saved, ...change.add]).map((row) => (
          <Row
            key={row.pick}
            row={row}
            isOn={shown.includes(row.pick)}
            // Unticking is always possible; a new tick isn't while nothing can be added.
            isOff={isSaving || Boolean(blockedWhy && !shown.includes(row.pick))}
            toggle={() => pickDrafts.set(room, toggled(change, row.pick, saved))}
          />
        ))}
      </ul>
      {saved.length === 0 && !isTouched && !isFullAuto && <p className={look.hint}>{NO_TOOLS}</p>}
      {blockedWhy && <p className={look.reason}>{blockedWhy}</p>}
      <Pending change={change} asks={!isQuiet(shown)} />
      <div className={look.buttons}>
        <Button
          offReason={why ?? undefined}
          pending={isSaving}
          onClick={() => void saving.save(change)}
        >
          Save tools
        </Button>
        {isTouched && <Button onClick={() => pickDrafts.clear(room)}>Discard</Button>}
      </div>
      <SaveOutcome
        saving={saving}
        usesDialog={!isQuiet(shown)}
        saved={saved}
        isFullAuto={isFullAuto}
      />
    </>
  );
}
