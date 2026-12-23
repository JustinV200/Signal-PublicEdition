// The calendar page's Advanced block (ds4 comms spec 2): the agenda cache and the last sync,
// whether a sign-in is saved, whether changes ask first, and the calendars with their counts.
// Never an event id. All text.
import { useMemo } from "react";
import type { AdvancedData } from "../../frame";
import { clockOf, FactList, StateTag, styles } from "../shared";
import { parseCalendarAdvanced } from "./parse";
import type { SyncStatus } from "./parse";

/** `✓ ok 14:10` or `✕ failed 14:10: <why>`, then the skipped calendars. */
function SyncWords({ sync }: { sync: SyncStatus | null }) {
  if (!sync) return <>never run</>;
  const at = sync.at ? clockOf(sync.at) : "";
  return (
    <>
      {sync.isOk ? (
        <StateTag shape="check" word={`ok ${at}`} />
      ) : (
        <StateTag shape="cross" word={`failed ${at}: ${sync.message ?? "no reason given"}`} />
      )}
      {sync.skipped.length > 0 && <span>skipped: {sync.skipped.join(", ")}</span>}
    </>
  );
}

/** The block. */
export function CalendarAdvanced({ data }: { data: AdvancedData }) {
  const extra = useMemo(() => parseCalendarAdvanced(data.extra), [data.extra]);
  if (!extra) return <p className={styles.quiet}>Reading…</p>;
  const updated = extra.cacheUpdated ? `updated ${clockOf(extra.cacheUpdated)} · ` : "";
  return (
    <FactList
      facts={[
        {
          term: "Agenda cache",
          value: `${updated}${extra.cacheEvents} events · `,
          copy: extra.cachePath,
        },
        { term: "Last sync", value: <SyncWords sync={extra.sync} /> },
        { term: "Sync status", value: "", copy: extra.syncStatusPath },
        {
          term: "Sign-in",
          value: extra.isSignInSaved ? "saved" : "none saved: run calendar add",
        },
        {
          term: "Change confirm",
          value: extra.isChangeConfirmed
            ? "On · changes to events Signal didn't add ask on this PC (.state/calendar.toml)"
            : "Off · changes to events don't ask",
        },
        {
          term: "Calendars",
          value:
            extra.calendars.map(({ name, count }) => `${name} (${count})`).join(", ") || "none",
        },
      ]}
    />
  );
}
