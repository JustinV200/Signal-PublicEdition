// The run part of the run settings form: jobs per run and search rounds (steppers), the model
// (the console's shared ModelChoice, so the ceiling and `(recommended)` follow the same rules as
// the Models page) and Pause runs with an optional end date and Resume now. Nothing here saves
// except Resume now (through `onResume`).
import { ModelChoice } from "../../../../models";
import { Button, Stepper, Switch } from "../../../../ui";
import type { Draft } from "./draft";
import type { RunSettingsView } from "./parseRunSettings";
import { recommendedModel, tomorrowIso } from "./settingsWords";
import styles from "./settings.module.css";

const MODEL_NOTE =
  "The run and its application subagents use this; reviewers stay Opus and the resume tailor stays Fable.";

interface RunPanelProps {
  draft: Draft;
  view: RunSettingsView;
  onChange: (draft: Draft) => void;
  /** Saves only the pause block (paused off, no end date). */
  onResume: () => void;
  /** Why Resume now is off (other edits are waiting), or undefined. */
  resumeReason?: string;
  isResuming: boolean;
}

function PauseRow({ draft, onChange, onResume, resumeReason, isResuming }: RunPanelProps) {
  const { pause } = draft;
  const edit = (change: Partial<typeof pause>) =>
    onChange({ ...draft, pause: { ...pause, ...change } });
  return (
    <div className={styles.group}>
      <div className={styles.pauseRow}>
        <span>Pause runs</span>
        <Switch
          label="Pause runs"
          isOn={pause.paused}
          onChange={(isOn) => edit({ paused: isOn })}
        />
        <label htmlFor="jh-pause-until">Pause until (optional)</label>
        <input
          id="jh-pause-until"
          type="date"
          className={styles.input}
          min={tomorrowIso()}
          value={pause.until ?? ""}
          onChange={(event) => edit({ until: event.target.value || null })}
        />
        {(pause.paused || pause.until) && (
          <Button pending={isResuming} disabledReason={resumeReason} onClick={onResume}>
            Resume now
          </Button>
        )}
      </div>
      <p className={styles.quiet}>
        A paused run skips and logs it. An end date skips every run before that day.
      </p>
    </div>
  );
}

/** The run block's fields. */
export function RunPanel(props: RunPanelProps) {
  const { draft, view, onChange } = props;
  const { run } = draft;
  const { limits, models } = view;
  const edit = (change: Partial<typeof run>) => onChange({ ...draft, run: { ...run, ...change } });
  const reason = models.find((row) => row.value === run.model)?.reason;
  return (
    <fieldset className={styles.fieldset}>
      <legend className={styles.legend}>Runs</legend>
      <div className={styles.group}>
        <h4 className={styles.groupHead}>Jobs to apply per run</h4>
        <Stepper
          label="Jobs to apply per run"
          value={run.perRun}
          bounds={limits.perRun}
          onChange={(perRun) => edit({ perRun })}
        />
      </div>
      <div className={styles.group}>
        <h4 className={styles.groupHead}>Search rounds before giving up</h4>
        <Stepper
          label="Search rounds before giving up"
          value={run.searchRounds}
          bounds={limits.searchRounds}
          onChange={(searchRounds) => edit({ searchRounds })}
        />
      </div>
      <div className={styles.group}>
        <label htmlFor="jh-model" className={styles.groupHead}>
          Model
        </label>
        <ModelChoice
          inputId="jh-model"
          choices={models.map((row) => row.value)}
          recommended={recommendedModel(models)}
          draft={run.model}
          describedBy="jh-model-note"
          onChange={(model) => edit({ model })}
        />
        <p id="jh-model-note" className={styles.quiet}>
          {reason && <>{reason} </>}
          {MODEL_NOTE}
        </p>
      </div>
      <PauseRow {...props} />
    </fieldset>
  );
}
