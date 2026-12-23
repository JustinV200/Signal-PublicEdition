// Throttled mode's switch, on Home under the agent list and on the phone's Home: only a few
// agents work at once while it is on. The state shown is the daemon's, from the store; a daemon
// too old to know the mode shows nothing here. It needs no question first: it stops nothing and
// is easy to undo. Saves and their failures are in saver.ts.
import { useSyncExternalStore } from "react";
import type { AgentTree, ThrottledChange, ThrottledMode } from "../api";
import { useStore } from "../state";
import { Button, Mark, Stepper, Switch } from "../ui";
import { throttledSaver } from "./saver";
import type { SaverView } from "./saver";
import styles from "./throttled.module.css";
import { AGENT_BOUNDS, DAEMON_DOWN, HINT, throttledWords } from "./words";

export interface ThrottledPanelProps {
  mode: ThrottledMode;
  tree: AgentTree | null;
  saving: SaverView;
  /** The daemon isn't answering: what is shown is the last known, and nothing can be changed. */
  isDown: boolean;
  onChange: (change: ThrottledChange) => void;
}

/** The control itself, from its values. */
export function ThrottledPanel({ mode, tree, saving, isDown, onChange }: ThrottledPanelProps) {
  const { pending, failed, problem } = saving;
  const isOn = pending.on ?? mode.on;
  const agents = pending.agents ?? failed?.agents ?? mode.agents;
  const offReason = isDown ? DAEMON_DOWN : undefined;
  const isSaving = Object.keys(pending).length > 0;
  return (
    <section className={styles.panel} aria-label="Throttled mode">
      <div className={styles.row}>
        <span className={styles.label}>Throttled mode</span>
        <Switch
          label="Throttled mode"
          isOn={isOn}
          onChange={(on) => onChange({ on })}
          disabledReason={offReason}
        />
        <span className={styles.saving} role="status">
          {isSaving && "Saving…"}
        </span>
      </div>
      <div className={styles.row}>
        <span>Agents at once</span>
        <Stepper
          label="Agents at once"
          value={agents}
          bounds={AGENT_BOUNDS}
          onChange={(value) => onChange({ agents: value })}
          offReason={offReason}
          isSteady
        />
      </div>
      {/* There on and off, so a press on the switch moves nothing. */}
      {!isDown && <p className={styles.now}>{throttledWords(mode, tree)}</p>}
      <p className={styles.hint}>{HINT}</p>
      {isDown && (
        <p className={styles.hint} role="status">
          <Mark shape="dashedRing" /> Can't read or change it now: {DAEMON_DOWN}. This is the last
          known.
        </p>
      )}
      {failed && (
        <p className={styles.problem} role="alert">
          <span>
            <Mark shape="cross" /> Throttled mode wasn't saved: {problem}
          </span>
          <Button offReason={offReason} onClick={() => onChange(failed)}>
            Try again
          </Button>
        </p>
      )}
    </section>
  );
}

/** The control on a page; nothing until the daemon said it knows the mode. */
export function ThrottledControl() {
  const { state, dispatch } = useStore();
  const saving = useSyncExternalStore(
    throttledSaver.subscribe,
    throttledSaver.read,
    throttledSaver.read,
  );
  const { throttled, tree, daemonUp } = state.agents;
  if (throttled === null) return null;
  const onChange = (change: ThrottledChange) =>
    void throttledSaver.change(change, {
      onSaved: (mode) =>
        dispatch({
          type: "server",
          event: { type: "throttled_mode", data: mode },
          now: Date.now(),
        }),
      onSignedOut: () => dispatch({ type: "auth", auth: "out" }),
    });
  return (
    <ThrottledPanel
      mode={throttled}
      tree={tree}
      saving={saving}
      isDown={daemonUp === false}
      onChange={onChange}
    />
  );
}
