// Advanced, "Abliterated models": what they may do beyond reading. Turning one on asks;
// turning it off never does.
import { useId, useRef, useState } from "react";
import type { AbliteratedSettings } from "../../../api";
import { Switch } from "../../../ui";
import { GrantQuestion } from "../GrantQuestion";
import { Line } from "../Line";
import styles from "../settings.module.css";
import type { SaveChoice } from "../useChoices";
import { useSave } from "../useSave";

export const ABLIT_HINT =
  "They find files by name and read them, nothing else, unless you allow more here. In rooms they never edit files or run commands.";
const STARTS = "It starts with the next agent. Turning it off works at once.";

export const ALLOWS = [
  {
    key: "main",
    words: "Act as Main, the agent that talks to you and can start others",
    ask: "Let abliterated models act as Main? Main is the agent that talks to you. It can start other agents, and they can edit files and run commands.",
  },
  {
    key: "manager",
    words: "Edit files, run commands and start other agents as managers",
    ask: "Let abliterated models edit files, run commands and start other agents as managers?",
  },
  {
    key: "building",
    words: "Edit files and run commands in building jobs",
    ask: "Let abliterated models edit files and run commands in building jobs?",
  },
  {
    key: "reviewing",
    words: "Edit files and run commands in reviewing jobs",
    ask: "Let abliterated models edit files and run commands in reviewing jobs?",
  },
  {
    key: "rooms",
    words: "Answer in rooms, reading only",
    ask: "Let abliterated models answer in rooms? They can read what the room allows, and never edit or run anything there.",
  },
] as const;

type Allow = (typeof ALLOWS)[number];

export function AblitGroup({ allowed, save }: { allowed: AbliteratedSettings; save: SaveChoice }) {
  const id = useId();
  const { run, problem, isSaving } = useSave();
  const [asking, setAsking] = useState<Allow["key"] | null>(null);
  const switches = useRef<HTMLDivElement>(null);

  const isOn = (key: Allow["key"]) =>
    key === "rooms" ? allowed.rooms : allowed.writeRoles.includes(key);
  const set = (key: Allow["key"], value: boolean) =>
    void run(() => save(`allow.${key}`, value), value ? "Off" : "On");
  const close = (key: Allow["key"]) => {
    setAsking(null);
    switches.current?.querySelector<HTMLButtonElement>(`[data-allow="${key}"] button`)?.focus();
  };

  return (
    <section className={styles.group} aria-labelledby={`${id}-title`}>
      <h3 id={`${id}-title`}>Abliterated models</h3>
      <p className={styles.hint}>{ABLIT_HINT}</p>
      <div ref={switches} className={styles.group}>
        {ALLOWS.map(({ key, words, ask }) => (
          <div key={key} className={styles.group}>
            <div className={styles.capRow}>
              <span>{words}</span>
              <span data-allow={key}>
                <Switch
                  label={words}
                  isOn={isOn(key)}
                  onChange={(value) => {
                    if (isSaving) return;
                    if (value) setAsking(key);
                    else set(key, false);
                  }}
                />
              </span>
            </div>
            {asking === key && (
              <GrantQuestion
                title={ask}
                yes="Yes"
                no="No"
                onYes={() => {
                  close(key);
                  set(key, true);
                }}
                onNo={() => close(key)}
              >
                <p className={styles.hint}>{STARTS}</p>
              </GrantQuestion>
            )}
          </div>
        ))}
      </div>
      {problem && (
        <Line shape="cross" role="alert">
          {problem}
        </Line>
      )}
    </section>
  );
}
