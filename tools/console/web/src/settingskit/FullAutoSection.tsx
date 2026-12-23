// Settings' FULL AUTO section (spec 7.4, plan D15): the switch for full
// auto. Turning it on first asks a y / n question that says what it does
// (nothing asks before it runs, for main and every manager); turning it off
// needs no question. The state shown is the store's, from the daemon's
// `full_auto` events, so every page agrees, and the header's FULL AUTO badge
// shows while it's on. The phone's Home shows this same section (its door
// has POST /api/full-auto too), warning and all.
import { useState } from "react";
import { setFullAuto, UnauthorizedError } from "../api";
import { useStore } from "../state";
import { Mark, Switch } from "../ui";
import { InlineConfirm } from "./InlineConfirm";
import { Section } from "./Section";
import styles from "./section.module.css";

const WARNING =
  "Turn full auto on? Every agent then runs any tool without asking you first: purchases, sends and deletes included.";
const HINT =
  "Off: risky actions wait for your Allow. On: nothing asks, for main and every manager, and the header shows FULL AUTO.";

/** The full-auto section. */
export function FullAutoSection() {
  const { state, dispatch } = useStore();
  const isOn = state.agents.fullAuto;
  const [isAsking, setIsAsking] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  const send = async (on: boolean) => {
    setIsSaving(true);
    setProblem(null);
    try {
      // The new state arrives as a `full_auto` event; the reply only confirms it.
      await setFullAuto(on);
    } catch (failure) {
      if (failure instanceof UnauthorizedError) dispatch({ type: "auth", auth: "out" });
      setProblem(failure instanceof Error ? failure.message : String(failure));
    } finally {
      setIsSaving(false);
    }
  };
  const onChange = (on: boolean) => {
    if (on) setIsAsking(true);
    else void send(false);
  };
  const onAnswer = (yes: boolean) => {
    setIsAsking(false);
    if (yes) void send(true);
  };

  return (
    <Section title="Full auto">
      <div className={styles.field}>
        <span className={styles.fieldLabel}>Run everything without asking</span>
        <Switch
          label="Full auto"
          isOn={isOn}
          onChange={onChange}
          disabledReason={isSaving ? "Working…" : undefined}
        />
        <span className={styles.meta}>{HINT}</span>
      </div>
      {isAsking && <InlineConfirm question={WARNING} onAnswer={onAnswer} />}
      {problem && (
        <p className={styles.meta} role="status">
          <Mark shape="cross" /> Full auto didn't change: {problem}
        </p>
      )}
    </Section>
  );
}
