// One part of the join report: its box, what it holds, and its own Save.
import { saveReport } from "../../../../../api/rooms";
import type { ReportOptIn, ReportTick } from "../../../../../api/rooms";
import { ActionLine, createHeldStore, look, refreshRoom } from "../../../../../rooms";
import type { useRoomAction } from "../../../../../rooms";
import { Button } from "../../../../../ui";
import { ReportContent } from "./ReportContent";
import { CLOSED_BOX, rowPlan, UNTICKED } from "./reportWords";
import type { FileBox, ReportDraft } from "./reportWords";

/** Unsaved ticks and texts by `<room>:<part>`, over a tab switch. Never a file path. */
export const reportDrafts = createHeldStore<ReportDraft>();

const NAMES: Record<ReportTick, string> = {
  files: "Files",
  information: "Information",
  scripts: "Your own scripts and tools",
};

export interface ReportRowProps {
  room: string;
  part: ReportTick;
  saved: ReportOptIn;
  /** Why nothing new can be shared now; null when it can. */
  blockedWhy: string | null;
  /** The file list and this row's write, kept by the report: a failed read unmounts the rows. */
  box: FileBox;
  setBox(box: FileBox): void;
  action: ReturnType<typeof useRoomAction>;
}

/** After `Share nothing`, no box ticked but not saved stays ticked. Typed text is kept. */
export function dropTicks(room: string) {
  for (const part of Object.keys(NAMES)) dropDraft(`${room}:${part}`, false);
}

function hasContent(part: ReportTick, saved: ReportOptIn): boolean {
  if (part === "files") return saved.files.length > 0;
  if (part === "scripts") return saved.scripts.length > 0;
  return Boolean(saved.information);
}

/** A saved row's draft goes; off sends no content, so then a typed text is kept. */
function dropDraft(key: string, isOn: boolean) {
  const kept = isOn ? {} : { ...reportDrafts.get(key) };
  delete kept.on;
  if (Object.keys(kept).length) reportDrafts.set(key, kept);
  else reportDrafts.clear(key);
}

/** One row's draft, plan and Save. */
function useReportRow(props: ReportRowProps) {
  const { room, part, saved, blockedWhy, box, setBox, action } = props;
  const key = `${room}:${part}`;
  const draft = reportDrafts.use(key) ?? {};
  const plan = rowPlan(part, saved, draft, box.typed);
  const why = !plan.isTouched
    ? "nothing changed"
    : (plan.error ?? (plan.isGiving ? blockedWhy : null));
  const save = async () => {
    const { change } = plan;
    if (!change || !("part" in change)) return;
    const done = change.on ? "Saved." : UNTICKED;
    const result = await action.run(() => saveReport(room, change), { lead: "Not saved", done });
    refreshRoom(room);
    if (!result) return;
    dropDraft(key, change.on);
    // Saved: the file box closes and starts empty.
    if (part === "files") setBox(CLOSED_BOX);
  };
  return { key, draft, plan, why, save };
}

export function ReportRow(props: ReportRowProps) {
  const { part, saved, blockedWhy, box, setBox, action } = props;
  const { key, draft, plan, why, save } = useReportRow(props);
  return (
    <div className={look.field}>
      <label className={look.check}>
        <input
          type="checkbox"
          checked={plan.isOn}
          disabled={action.isPending || (!plan.isOn && blockedWhy !== null)}
          onChange={(event) => reportDrafts.set(key, { ...draft, on: event.target.checked })}
        />
        {NAMES[part]}
      </label>
      <ReportContent
        part={part}
        saved={saved}
        isOn={plan.isOn}
        draft={draft}
        setDraft={(change) => reportDrafts.set(key, { ...draft, ...change })}
        box={box}
        setBox={setBox}
      />
      {saved.ticked.includes(part)
        ? !hasContent(part, saved) && (
            <p className={look.hint}>Ticked, but there&apos;s nothing to share yet.</p>
          )
        : hasContent(part, saved) && <p className={look.hint}>Kept on this PC, not shared.</p>}
      <div className={look.buttons}>
        <Button
          offReason={why ?? undefined}
          pending={action.isPending}
          ariaLabel={`Save ${NAMES[part]}`}
          onClick={() => void save()}
        >
          Save
        </Button>
        {why && why !== "nothing changed" && <span className={look.reason}>{why}</span>}
      </div>
      <ActionLine action={action} />
    </div>
  );
}
