// The settings form for a set of rows (ds3 frame spec 3.7): the side column's basic
// rows and the drawer's `More settings` both use it. Drafts are kept by id and
// only the ones that differ from the saved value are sent, in one call. A refused
// value keeps what was typed and shows its words under its field (the good ones
// saved); Discard puts the saved values back. After a save the page is read again and
// focus moves to the result line. With a page's settings layout the fields sit in its
// sections (a key missing from its file shows its default); without one they are flat or
// grouped by file.
import { useEffect, useRef, useState } from "react";
import { saveToolSettings } from "../../../api";
import type { PageSettingRow, SettingsSaveResult } from "../../../api";
import { Button, Mark } from "../../../ui";
import { changedValues, valueText } from "../../../views/setup";
import { fileGroups } from "./fileGroups";
import { SectionBlock } from "./layout/SectionBlock";
import { placeRows, withSavedDefault, type PlacedRows } from "./layout/placeRows";
import type { FieldControl, SettingsLayout } from "./layout/types";
import { draftsAfterSave, resultLines } from "./saveWords";
import { SettingField } from "./SettingField";
import styles from "./side.module.css";

interface SettingsFormProps {
  tool: string;
  rows: readonly PageSettingRow[];
  /** Group the fields under their file's name (when the rows come from more than one file). */
  groupByFile?: boolean;
  /** The page's own grouping of the rows; set, it replaces the flat and file-grouped forms. */
  layout?: SettingsLayout;
  /** Reads the page again after a save; the drafts that saved are dropped once it's done. */
  onSaved: () => Promise<void>;
}

/** What the last save did: its result, or why it couldn't run. */
type SaveOutcome =
  { kind: "result"; result: SettingsSaveResult } | { kind: "failed"; words: string };

const MARKS = { ok: "check", bad: "cross" } as const;

/** The result lines under the buttons, in words. */
function ResultLines({
  outcome,
  rows,
}: {
  outcome: SaveOutcome | null;
  rows: readonly PageSettingRow[];
}) {
  if (!outcome) return null;
  if (outcome.kind === "failed") {
    return (
      <p className={styles.bad}>
        <Mark shape="cross" /> failed: {outcome.words}
      </p>
    );
  }
  const lines = resultLines(outcome.result, new Set(rows.map((row) => row.id)));
  return (
    <>
      {lines.map((line) => (
        <p key={line.text} className={styles[line.tone]}>
          {line.tone !== "quiet" && <Mark shape={MARKS[line.tone]} />} {line.text}
        </p>
      ))}
    </>
  );
}

/** The fields, Save changes and Discard, and the result line. */
export function SettingsForm({
  tool,
  rows: savedRows,
  groupByFile = false,
  layout,
  onSaved,
}: SettingsFormProps) {
  const [typed, setTyped] = useState<Readonly<Record<string, string>>>({});
  const [refusals, setRefusals] = useState<Readonly<Record<string, string>>>({});
  const [outcome, setOutcome] = useState<SaveOutcome | null>(null);
  const resultRef = useRef<HTMLDivElement>(null);
  // After a save, focus moves to its result: Save turns itself off once nothing is left to
  // change, which would drop focus to the page (ds3 frame spec 7).
  useEffect(() => {
    if (outcome) resultRef.current?.focus();
  }, [outcome]);
  const [isSaving, setIsSaving] = useState(false);

  const rows = layout ? savedRows.map(withSavedDefault) : savedRows;
  const draftOf = (row: PageSettingRow) => typed[row.id] ?? valueText(row.value, row.type);
  const drafts = Object.fromEntries(rows.map((row) => [row.id, draftOf(row)]));
  const changed = changedValues(rows, drafts);
  const hasChanges = Object.keys(changed).length > 0;

  const edit = (id: string, text: string) => {
    setTyped((old) => ({ ...old, [id]: text }));
    setRefusals((old) => {
      const next = { ...old };
      delete next[id];
      return next;
    });
  };
  const discard = () => {
    setTyped({});
    setRefusals({});
    setOutcome(null);
  };
  const save = async () => {
    setIsSaving(true);
    try {
      const result = await saveToolSettings(tool, changed);
      setOutcome({ kind: "result", result });
      setRefusals(result.errors);
      await onSaved();
      // A saved value now shows as setup stored it; a refused one keeps what was typed.
      setTyped((old) => draftsAfterSave(old, result.set));
    } catch (failure) {
      setOutcome({
        kind: "failed",
        words: failure instanceof Error ? failure.message : String(failure),
      });
    } finally {
      setIsSaving(false);
    }
  };

  const field = (row: PageSettingRow, control?: FieldControl) => (
    <SettingField
      key={row.id}
      row={row}
      draft={draftOf(row)}
      refusal={refusals[row.id] ?? ""}
      control={control}
      onChange={(text) => edit(row.id, text)}
    />
  );
  const laidOutFields = ({ sections, other, controls }: PlacedRows) => (
    <>
      {sections.map((placed) => (
        <SectionBlock
          key={placed.section.id}
          placed={placed}
          renderField={(row) => field(row, controls.get(row.id))}
          editedIds={new Set(Object.keys(changed))}
          refusedIds={new Set(Object.keys(refusals))}
        />
      ))}
      {other.length > 0 && (
        <div className={styles.fileGroup}>
          <h3 className={styles.subhead}>Other settings</h3>
          {other.map((row) => field(row))}
        </div>
      )}
    </>
  );
  const fields = () => {
    if (layout) return laidOutFields(placeRows(rows, layout));
    if (!groupByFile) return rows.map((row) => field(row));
    return fileGroups(rows).map((group) => (
      <div key={group.file} className={styles.fileGroup}>
        <h3 className={styles.subhead} title={group.file}>
          {group.title}
        </h3>
        {group.rows.map((row) => field(row))}
      </div>
    ));
  };
  return (
    <div className={styles.form}>
      {fields()}
      <div className={styles.formFoot}>
        <Button
          primary
          onClick={() => void save()}
          pending={isSaving}
          quietReason={hasChanges ? undefined : "nothing changed"}
        >
          Save changes
        </Button>
        {hasChanges && <Button onClick={discard}>Discard</Button>}
      </div>
      <div ref={resultRef} className={styles.result} role="status" tabIndex={-1}>
        <ResultLines outcome={outcome} rows={rows} />
      </div>
    </div>
  );
}
