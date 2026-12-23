// The brief page's Advanced block (ds4 comms spec 5): the log, the bookmark, the last
// deliveries, the prompt hook (whether it is added to Claude Code, from the check row) and its log, and the away file, then the hook log's last lines as plain
// text (it holds session ids, decisions and timings, never prompt text).
import { useMemo } from "react";
import type { ToolHealth } from "../../../api";
import type { AdvancedData } from "../../frame";
import { clockOf, FactList, LogTail, styles, useNow, weekdayOf, whenShort } from "../shared";
import { parseBriefAdvanced } from "./parse";
import type { BriefAdvancedData } from "./parse";

const KEEP_DAYS = 7;
/** What each delivery surface is called on the page. */
const SURFACES: Record<string, string> = {
  session: "a Claude session",
  managed: "a managed agent",
  console: "this console",
};

/** `last: a Claude session at 13:40, acked 13:42`; "" when nothing was delivered yet. */
function lastDelivery(extra: BriefAdvancedData, now: number): string {
  const last = extra.deliveries.last;
  if (!last) return "";
  const surface = SURFACES[last.surface] ?? last.surface;
  const at = last.at ? ` at ${whenShort(last.at, now)}` : "";
  const acked = last.ackedAt ? `, acked ${whenShort(last.ackedAt, now)}` : ", not acked";
  return ` · last: ${surface}${at}${acked}`;
}

/**
 * `on · until Thu 17:00 (you gave the end) · held since seq 1160`, or `off`. Away mode's own
 * record decides: it is on exactly when it has an end (`away_status` gives `ends_at` only
 * then), so asleep with away mode off reads `off`.
 */
function awayWords(away: BriefAdvancedData["away"]): string {
  if (!away.endsAt) return "off";
  const until = ` · until ${weekdayOf(away.endsAt)} ${clockOf(away.endsAt)}`;
  const given = away.isEndGiven ? " (you gave the end)" : "";
  return `on${until}${given} · held since seq ${away.sinceSeq}`;
}

/**
 * ` · added to Claude Code` or ` · not added to Claude Code` from the check row's `wired`
 * (the brief's server and its one UserPromptSubmit hook are all in Claude Code's config);
 * "" before the first status read, so the row never guesses.
 */
function hookWords(status: ToolHealth | null): string {
  if (!status) return "";
  return status.wired ? " · added to Claude Code" : " · not added to Claude Code";
}

/** The block. */
export function BriefAdvanced({ data }: { data: AdvancedData }) {
  const extra = useMemo(() => parseBriefAdvanced(data.extra), [data.extra]);
  const now = useNow();
  if (!extra) return <p className={styles.quiet}>Reading…</p>;
  const compacted = extra.compactedAt ? ` · compacted ${weekdayOf(extra.compactedAt)}` : "";
  return (
    <div className={styles.view}>
      <FactList
        facts={[
          {
            term: "Log",
            value: `${extra.logLines} lines, ${extra.entries} entries${compacted} · `,
            copy: extra.logPath,
          },
          { term: "Bookmark", value: `through seq ${extra.bookmark}` },
          {
            term: "Deliveries",
            value: `${extra.deliveries.kept} kept (${KEEP_DAYS} days)${lastDelivery(extra, now)}`,
          },
          {
            term: "Prompt hook",
            value: `UserPromptSubmit${hookWords(data.status)} · log `,
            copy: extra.hookLog,
          },
          { term: "Away file", value: awayWords(extra.away) },
        ]}
      />
      <LogTail lines={extra.hookTail} label="Last hook lines" />
    </div>
  );
}
