// Home's summary: one full-width row each for Claude, Chat, Tasks and Voice,
// its state in words, and a tap opens that tab (Claude's opens Chat).
import { chatNewCount, useStore } from "../../state";
import type { AppState } from "../../state";
import { newWords, toDotPhase } from "../../status";
import { formatClock, useTicker } from "../../time";
import { Mark } from "../../ui";
import { headerCounts } from "../tasks";
import { useNav } from "../nav";
import type { MobileTab } from "../nav";
import { claudeWords } from "../words";
import styles from "./home.module.css";

// Claude's working clock counts in seconds.
const TICK_MS = 1000;

interface Summary {
  label: string;
  words: string;
  tab: MobileTab;
}

/** `2 new · last 14:05`, `nothing new · last 14:05` or `no messages yet`. */
function chatSummary(state: AppState): string {
  const last = state.messages.at(-1);
  if (!last) return "no messages yet";
  return `${newWords(chatNewCount(state)) ?? "nothing new"} · last ${formatClock(last.at)}`;
}

/** `4 active · 2 needs you · overall 58%`, or why there is no count. */
function tasksSummary(state: AppState): string {
  if (!state.tasks) return "not known yet";
  const total = state.tasks.active.length + state.tasks.queued.length;
  return total === 0 ? "nothing in progress" : headerCounts(state.tasks);
}

/** `running · listening` or `stopped`. */
function voiceSummary(state: AppState): string {
  const voice = state.server?.voice;
  if (!voice) return "not known yet";
  return voice.running ? `running · ${toDotPhase(voice)}` : "stopped";
}

/** The four rows, read off the store at `now`. */
function summaries(state: AppState, now: number): Summary[] {
  return [
    { label: "Claude", words: claudeWords(state, now).short, tab: "chat" },
    { label: "Chat", words: chatSummary(state), tab: "chat" },
    { label: "Tasks", words: tasksSummary(state), tab: "tasks" },
    { label: "Voice", words: voiceSummary(state), tab: "voice" },
  ];
}

/** The summary rows. */
export function SummaryRows() {
  const { state } = useStore();
  const { go } = useNav();
  const now = useTicker(TICK_MS);
  return (
    <div className={styles.summaries}>
      {summaries(state, now).map((row) => (
        <button
          key={row.label}
          type="button"
          className={styles.summary}
          onClick={() => go(row.tab)}
        >
          <span className="hud-label">{row.label}</span>
          <span className={styles.summaryWords}>{row.words}</span>
          <Mark shape="triangle" />
        </button>
      ))}
    </div>
  );
}
