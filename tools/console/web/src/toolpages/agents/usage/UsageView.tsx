// The usage page's view (ds3 agents spec 2): the plan windows in full (5-hour, weekly and
// the Fable week), then how many subagents run, then the guard: whether new agents may
// start, why, today's cost and what happens when usage is unknown. A window with no
// reading says so in words and draws no meter. The limit figures aren't reported, so
// there is no tick (TODO: add one when they are; see this folder's README).
import { useMemo } from "react";
import { useTicker } from "../../../time";
import type { ListState } from "../../frame";
import { Meter } from "../shared/Meter";
import styles from "../agents.module.css";
import { parseUsageView } from "./parse";
import type { LastReadingData, UsageGuardData, UsageWindowData } from "./parse";
import { sourceSentence } from "../../../shell/header/readingWords";
import { GUARD_DOWN_LINE, guardWords } from "./guardWords";
import { agentsLine, noReadingLine, windowWords } from "./usageWords";

/** How often the `in 1 h 20 m` words are re-worked out. */
const CLOCK_MS = 30_000;

interface WindowBlockProps {
  title: string;
  window: UsageWindowData | null;
  isWeekly: boolean;
  now: number;
  last: LastReadingData | null;
}

/** One window: head, the number, the meter and its two time lines; or `no reading yet`. */
function WindowBlock({ title, window, isWeekly, now, last }: WindowBlockProps) {
  if (!window) {
    return (
      <section className={styles.windowBlock}>
        <h3 className={styles.windowHead}>{title}</h3>
        <p className={styles.noReading}>{noReadingLine(last, now)}</p>
        {last && <p className={styles.quiet}>Source: {sourceSentence(last.source)}.</p>}
      </section>
    );
  }
  const words = windowWords(window, now, isWeekly);
  return (
    <section className={styles.windowBlock}>
      <h3 className={styles.windowHead}>{title}</h3>
      <p className={styles.bigNumber}>{words.used}</p>
      <Meter percent={window.usedPct} label={`${title} used`} size="thick" />
      <p className={styles.quiet}>{words.resets}</p>
      {words.reading && <p className={styles.quiet}>{words.reading}</p>}
    </section>
  );
}

/** The guard: new agents going ahead or paused, why, the cost and the poll, all in words. */
function GuardBlock({ guard, now }: { guard: UsageGuardData | null; now: number }) {
  if (!guard) return <p className={styles.quiet}>{GUARD_DOWN_LINE}</p>;
  const words = guardWords(guard, now);
  return (
    <div className={styles.guard}>
      <p>
        <strong>{words.status}</strong>
        {words.reason && ` · ${words.reason}`}
      </p>
      <p className={styles.quiet}>{words.cost}</p>
      <p className={styles.quiet}>{words.unknown}</p>
      <p className={styles.quiet}>{words.poll}</p>
    </div>
  );
}

/** The usage sheet's content. */
export function UsageView({ data, state }: { data: unknown; state: ListState }) {
  const now = useTicker(CLOCK_MS);
  const view = useMemo(() => parseUsageView(data), [data]);
  if (!view?.hasFile) return state.empty;
  const last = view.lastReading;
  return (
    <div className={styles.usage}>
      <div className={styles.windows}>
        <WindowBlock
          title="5-hour window"
          window={view.fiveHour}
          isWeekly={false}
          now={now}
          last={last}
        />
        <WindowBlock title="Weekly" window={view.sevenDay} isWeekly now={now} last={last} />
        <WindowBlock title="Fable week" window={view.fableWeek} isWeekly now={now} last={null} />
      </div>
      <p>
        <strong>Agents</strong> {agentsLine(view)}
      </p>
      <GuardBlock guard={view.guard} now={now} />
    </div>
  );
}
