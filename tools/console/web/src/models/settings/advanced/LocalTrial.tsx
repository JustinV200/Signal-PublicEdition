// Advanced, "Local model for building jobs": the owner says which local model passed a trial.
import { useId, useRef, useState } from "react";
import type { Catalog, ModelSettings } from "../../../api";
import { InlineConfirm } from "../../../settingskit";
import { Button, Select } from "../../../ui";
import { Line } from "../Line";
import { nameOf } from "../modelNames";
import styles from "../settings.module.css";
import type { SaveChoice } from "../useChoices";
import { useSave } from "../useSave";
import { localChoices } from "./roleWords";

interface LocalTrialProps {
  trial: ModelSettings["trial"];
  catalog: Catalog | null;
  save: SaveChoice;
}

export function LocalTrial({ trial, catalog, save }: LocalTrialProps) {
  const id = useId();
  const { run, problem } = useSave();
  const [chosen, setChosen] = useState<string | null>(null);
  const [isAsking, setIsAsking] = useState(false);
  const opener = useRef<HTMLSpanElement>(null);
  const models = localChoices(catalog);
  const picked = chosen ?? models[0]?.ref ?? "";

  const answer = (isYes: boolean) => {
    setIsAsking(false);
    requestAnimationFrame(() => opener.current?.querySelector("button")?.focus());
    if (isYes) void run(() => save("trial.building", picked));
  };

  return (
    <section className={styles.group} aria-labelledby={`${id}-title`}>
      <h3 id={`${id}-title`}>Local model for building jobs</h3>
      <p className={styles.hint}>
        Signal gives building jobs to a local model by itself only after you say it passed a trial
        on real past jobs.
      </p>
      {trial ? (
        <>
          <Line shape="check">{`${nameOf(trial.model, catalog)} passed on ${trial.passedOn}.`}</Line>
          <Button onClick={() => void run(() => save("trial.building", null))}>Take it back</Button>
        </>
      ) : (
        <>
          <Line shape="ring">No model has passed yet.</Line>
          {isAsking ? (
            <InlineConfirm
              question={`Let Signal give building jobs to ${nameOf(picked, catalog)} by itself?`}
              onAnswer={answer}
            />
          ) : (
            <div className={styles.capRow}>
              <label htmlFor={id}>Model</label>
              <Select
                id={id}
                options={models.map((m) => ({ value: m.ref, label: m.label }))}
                value={picked}
                onChange={setChosen}
                emptyLabel="no local model to choose"
                disabledReason={models.length ? undefined : "no local model to choose"}
              />
              <span ref={opener}>
                <Button
                  disabledReason={models.length ? undefined : "no local model to choose"}
                  onClick={() => setIsAsking(true)}
                >
                  It passed the trial
                </Button>
              </span>
            </div>
          )}
        </>
      )}
      {problem && (
        <Line shape="cross" role="alert">
          {problem}
        </Line>
      )}
    </section>
  );
}
