// The Make one with Claude panel (ds2 5): say what the skill should do, Start. A refusal
// (one run at a time, skill-creator missing) shows as one alert line in the server's words.
import { Button, Mark } from "../../ui";
import styles from "./panels.module.css";
import type { useMake } from "./useMake";

const NEEDS_IDEA = "say what the skill should do first";
const EXPLAIN =
  "Main hands this to a manager running skill-creator in a scratch worktree that is never committed or pushed. Its questions show here as dialogs. The finished skill lands under Not approved, for you to review like an import.";
const PLACEHOLDER = "Summarise a meeting transcript into decisions, owners and dates";

/** The make form. */
export function MakePanel({
  make,
  onCancel,
}: {
  make: ReturnType<typeof useMake>;
  onCancel: () => void;
}) {
  const isBlank = !make.idea.trim();
  return (
    <div className={`panel ${styles.panel} anim-view`}>
      <h3 className={styles.title}>Make a skill with Claude</h3>
      <label className={styles.hint} htmlFor="skill-idea">
        What should the skill do?
      </label>
      <textarea
        id="skill-idea"
        className={`${styles.field} ${styles.area}`}
        rows={3}
        value={make.idea}
        placeholder={PLACEHOLDER}
        onChange={(event) => make.setIdea(event.target.value)}
      />
      <p className={styles.hint}>{EXPLAIN}</p>
      {make.error && (
        <p className={styles.alert} role="alert">
          <Mark shape="cross" /> {make.error}
        </p>
      )}
      <div className={styles.buttons}>
        <Button
          primary
          awaitsInput={isBlank}
          quietReason={isBlank ? NEEDS_IDEA : undefined}
          pending={make.isBusy}
          onClick={make.start}
        >
          Start
        </Button>
        <Button onClick={onCancel}>Cancel</Button>
      </div>
    </div>
  );
}
