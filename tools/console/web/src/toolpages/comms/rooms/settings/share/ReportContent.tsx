// What each join report part holds: the saved content, and its editor while the box is ticked.
import type { ReportOptIn, ReportTick } from "../../../../../api/rooms";
import { look } from "../../../../../rooms";
import { Button, formatSize, visiblePath } from "../../../../../ui";
import { inputClass } from "../../shared";
import { MAX_INFORMATION, MAX_SCRIPT_ABOUT, MAX_SCRIPT_NAME, MAX_SCRIPTS } from "./reportWords";
import type { FileBox, ReportDraft, Script } from "./reportWords";

export interface ContentProps {
  part: ReportTick;
  saved: ReportOptIn;
  isOn: boolean;
  draft: ReportDraft;
  setDraft(change: ReportDraft): void;
  /** The typed file list: kept only while the section is open, never held. */
  box: FileBox;
  setBox(box: FileBox): void;
}

function Files({ saved, isOn, box, setBox }: ContentProps) {
  const { typed, isChanging } = box;
  return (
    <>
      <p className={look.hint}>
        Only each file&apos;s name and size are sent, never what&apos;s in it.
      </p>
      <ul className={look.plainList}>
        {saved.files.map((file, index) => (
          <li key={index}>
            File: <bdi dir="ltr">{visiblePath(file.name)}</bdi> · {formatSize(file.size)}
          </li>
        ))}
      </ul>
      {isOn && !isChanging && (
        <Button onClick={() => setBox({ typed, isChanging: true })}>Change files</Button>
      )}
      {isOn && isChanging && (
        <>
          <textarea
            className={inputClass}
            rows={4}
            aria-label="Files to list, one full path per line"
            value={typed}
            onChange={(event) => setBox({ typed: event.target.value, isChanging })}
          />
          <p className={look.hint}>One full path per line. Saving replaces the list above.</p>
        </>
      )}
    </>
  );
}

function Information({ saved, isOn, draft, setDraft }: ContentProps) {
  const text = draft.information ?? saved.information ?? "";
  if (!isOn) return <p className={look.hint}>{visiblePath(saved.information ?? "")}</p>;
  return (
    <>
      <label className={look.field}>
        Information members get
        <textarea
          className={inputClass}
          rows={3}
          maxLength={MAX_INFORMATION}
          value={text}
          onChange={(event) => setDraft({ information: event.target.value })}
        />
      </label>
      <p className={look.hint}>
        {text.length} of {MAX_INFORMATION} characters
      </p>
    </>
  );
}

function ScriptRow(props: { row: Script; index: number; set(row: Script): void; drop(): void }) {
  const { row, index, set, drop } = props;
  return (
    <div className={look.buttons}>
      <label className={look.field}>
        Script {index + 1} name
        <input
          className={inputClass}
          maxLength={MAX_SCRIPT_NAME}
          value={row.name}
          onChange={(event) => set({ ...row, name: event.target.value })}
        />
      </label>
      <label className={look.field}>
        What it does
        <input
          className={inputClass}
          maxLength={MAX_SCRIPT_ABOUT}
          value={row.about ?? ""}
          onChange={(event) => set({ ...row, about: event.target.value })}
        />
      </label>
      <Button ariaLabel={`Remove script ${index + 1}`} onClick={drop}>
        Remove
      </Button>
    </div>
  );
}

function Scripts({ saved, isOn, draft, setDraft }: ContentProps) {
  const rows = draft.scripts ?? saved.scripts;
  if (!isOn) {
    return (
      <ul className={look.plainList}>
        {saved.scripts.map((row, index) => (
          <li key={index}>
            Script: <bdi dir="ltr">{visiblePath(row.name)}</bdi> {visiblePath(row.about ?? "")}
          </li>
        ))}
      </ul>
    );
  }
  const set = (scripts: Script[]) => setDraft({ scripts });
  return (
    <>
      {rows.map((row, index) => (
        <ScriptRow
          key={index}
          row={row}
          index={index}
          set={(next) => set(rows.map((each, at) => (at === index ? next : each)))}
          drop={() => set(rows.filter((_, at) => at !== index))}
        />
      ))}
      {rows.length < MAX_SCRIPTS && (
        <Button onClick={() => set([...rows, { name: "", about: null }])}>Add</Button>
      )}
    </>
  );
}

const CONTENT = { files: Files, information: Information, scripts: Scripts };

export function ReportContent(props: ContentProps) {
  const Content = CONTENT[props.part];
  return <Content {...props} />;
}
