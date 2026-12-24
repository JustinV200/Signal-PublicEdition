// The new shell's Help band (ds1 3.4): three blocks for the new tabs, what
// each tab is for (with Open Settings), the keys, and what to do when
// something is wrong, then the `console open` command with Copy. Its head has
// Take the tour (at the last stop reached) and Open Settings. Toggled by
// the header's Help button and Esc; it sits between the header and `main`,
// outside the scroller, and scrolls in its own box past 60vh.
import { useStore } from "../../state";
import { Button, OpenCommand } from "../../ui";
import { loadTourStop } from "../tour/tourMemory";
import { resumeIndex, stopActions } from "../tour/tourStops";
import { useShellTourStops } from "../tour/useShellTourStops";
import styles from "./help.module.css";

type TermRows = ReadonlyArray<readonly [string, string]>;

const TABS: TermRows = [
  [
    "Home",
    "the chat with Main and its managers, with the agent tree beside it. Click an agent to talk to it; requests that need your OK are pinned at the top.",
  ],
  [
    "A tool tab",
    "that tool's page: its status, settings and its own view. A tool gets a tab when it is set up, Active and Show tab is on.",
  ],
  [
    "Settings",
    "the tools' switches, the look, models, full auto and Advanced (console health, devices and the header's usage).",
  ],
];

const KEYS: TermRows = [
  ["Enter / Shift+Enter", "send / new line"],
  ["Up / Down", "on an empty box: recall sent messages"],
  ["Ctrl+1", "Home"],
  ["Ctrl+2 to Ctrl+8", "the tool tabs, in row order (each tab's tooltip names its key)"],
  ["Ctrl+9", "Settings"],
  ["Alt+P", "on a manager in Home's tree: pin or unpin it"],
  ["Delete", "on a manager in Home's tree: ask to close it"],
  ["Left / Right", "on a tab: move along the tab row (Enter opens one)"],
  ["Home / End", "on a tab: the first or last tab"],
  [
    "Right-click",
    "on an agent, a schedule or a health check: Copy context, to paste to another agent (the Menu key or Shift+F10 works too)",
  ],
  ["Esc", "close this help"],
];

const WRONG_TEXT =
  'Start at Settings > Tools, then Advanced > Console health; a row that isn\'t OK says how to fix it. The Settings tab says "1 needs a look" while a console check fails.';
const OPEN_LEAD =
  "If the page stays stuck or signs out, this starts the console again and opens a signed-in window";

/** One block's terms and their words; keys show as `<kbd>`. */
function TermList({ rows, isKeys = false }: { rows: TermRows; isKeys?: boolean }) {
  return (
    <dl className={styles.list}>
      {rows.map(([term, text]) => (
        <div key={term} className={styles.item}>
          <dt>{isKeys ? <kbd>{term}</kbd> : term}</dt>
          <dd>{text}</dd>
        </div>
      ))}
    </dl>
  );
}

/** The band's panel; nothing while Help is closed. */
export function ShellHelp() {
  const { state, dispatch } = useStore();
  const stops = useShellTourStops();
  if (!state.helpOpen) return null;
  const openSettings = () => {
    dispatch({ type: "help", open: false });
    dispatch({ type: "view", view: "system" });
  };
  // The store's `tour` action closes Help and opens the stop.
  const startTour = () => stopActions(stops[resumeIndex(stops, loadTourStop())]).forEach(dispatch);
  return (
    <section className={`frame anim-fade ${styles.frame}`}>
      {/* Focusable, so its own scroll (past 60vh) works from the keyboard too. */}
      <div className={`panel ${styles.help}`} tabIndex={0} role="group" aria-label="Help">
        <div className={styles.head}>
          <h2 className={styles.title}>What each tab is for</h2>
          <span className={styles.headButtons}>
            <Button onClick={startTour}>Take the tour</Button>
            <Button onClick={openSettings}>Open Settings</Button>
          </span>
        </div>
        <TermList rows={TABS} />
        <h2 className={styles.title}>Keys</h2>
        <TermList rows={KEYS} isKeys />
        <h2 className={styles.title}>If something is wrong</h2>
        <p className={styles.note}>{WRONG_TEXT}</p>
        <OpenCommand lead={OPEN_LEAD} command={state.openCommand} />
      </div>
    </section>
  );
}
