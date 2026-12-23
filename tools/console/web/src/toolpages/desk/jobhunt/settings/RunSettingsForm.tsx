// The run settings panel: a collapsible block (closed at first) whose summary line says what is
// set, and inside it the schedule, what to look for, the run fields and one Save. Edits change only the draft;
// Save sends the blocks to the server (which refuses in words), then the page reads the
// settings again. A read that changes the saved settings replaces the draft; the result line stays.
import { useState } from "react";
import { postToolAction } from "../../../../api";
import { Button, Mark } from "../../../../ui";
import desk from "../../desk.module.css";
import { problemOf, toBody } from "./draft";
import type { Draft } from "./draft";
import type { RunSettingsView } from "./parseRunSettings";
import { RunPanel } from "./RunPanel";
import { SchedulePanel } from "./SchedulePanel";
import { nextRunLine, summaryLine } from "./settingsWords";
import styles from "./settings.module.css";
import { WhatToLookFor } from "./WhatToLookFor";
import { RUN_SETTINGS_PATH } from "./useRunSettings";

const SAVED_WORDS = "Saved. Applies from the next run.";
const RESUME_FIRST = "Save or discard your other changes first";

interface FormProps {
  view: RunSettingsView;
  /** Reads the settings again after a write. */
  onSaved: () => void;
}

/** The panel. */
export function RunSettingsForm({ view, onSaved }: FormProps) {
  const savedKey = JSON.stringify(view.settings);
  const [seenKey, setSeenKey] = useState(savedKey);
  const [draft, setDraft] = useState<Draft>(view.settings);
  const [result, setResult] = useState<{ words: string; isOk: boolean } | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  // A fresh read starts the draft over (adjusting state during render, not in an effect).
  // Only when the saved settings really changed: a note sent or removed re-reads the page too.
  if (seenKey !== savedKey) {
    setSeenKey(savedKey);
    setDraft(view.settings);
  }
  const saved = view.settings;
  const isEdited = toBody(draft, saved) !== null;
  // A broken config file shows defaults, so Save must rewrite it even with no edits.
  const body = toBody(draft, saved, Boolean(view.configError));
  const problem = problemOf(draft);
  const savedPause = { ...draft, pause: saved.pause };
  const otherEdits = toBody(savedPause, saved) !== null;

  /** Posts `payload`; a refusal is worded under the form and never thrown. */
  const write = async (payload: unknown) => {
    setIsSaving(true);
    setResult(null);
    try {
      await postToolAction(RUN_SETTINGS_PATH, payload);
      setResult({ words: SAVED_WORDS, isOk: true });
      onSaved();
    } catch (error) {
      setResult({ words: error instanceof Error ? error.message : String(error), isOk: false });
    }
    setIsSaving(false);
  };

  return (
    <details className={styles.panel}>
      <summary className={styles.summaryRow}>
        <span className={styles.summaryTitle}>Run settings</span>
        <span className={styles.quiet}>{summaryLine(view)}</span>
      </summary>
      <div className={styles.form}>
        {view.configError && (
          <p className={styles.problem}>
            <Mark shape="cross" /> {view.configError}. Saving replaces the broken file.
          </p>
        )}
        <SchedulePanel draft={draft} limits={view.limits} onChange={setDraft} />
        {view.words.warnings.map((line) => (
          <p key={line} className={styles.warning}>
            <Mark shape="diamond" /> {line}
          </p>
        ))}
        <p className={styles.quiet}>{nextRunLine(view)} (without unsaved changes)</p>
        <WhatToLookFor draft={draft} view={view} onChange={setDraft} />
        <RunPanel
          draft={draft}
          view={view}
          onChange={setDraft}
          isResuming={isSaving}
          resumeReason={otherEdits ? RESUME_FIRST : undefined}
          onResume={() => void write({ pause: { paused: false, until: null } })}
        />
        <div className={styles.saveBar}>
          <Button
            primary
            pending={isSaving}
            disabledReason={problem ?? (body ? undefined : "no changes")}
            onClick={() => body && void write(body)}
          >
            Save
          </Button>
          {isEdited && (
            <Button onClick={() => setDraft(saved)} quietReason={isSaving ? "Saving" : undefined}>
              Discard
            </Button>
          )}
          {result && (
            <span role="status" className={result.isOk ? styles.status : desk.errorWords}>
              <Mark shape={result.isOk ? "check" : "cross"} /> {result.words}
            </span>
          )}
        </div>
      </div>
    </details>
  );
}
