// The mail digest page's Advanced block (ds4 comms spec 3): the files a run keeps, how many
// announced keys it remembers, whether the assignment checker is set up (it only ever runs
// from a terminal: it may need Duo) and the log's last lines as plain text.
import { useMemo } from "react";
import type { AdvancedData } from "../../frame";
import { FactList, LogTail, styles, useNow, whenShort } from "../shared";
import { parseDigestAdvanced } from "./parse";

const KEEP_DAYS = 30;
const CHECKER_RULE = "on demand only: it may need Duo, so it runs from a terminal, never from here";

/** The block. */
export function DigestAdvanced({ data }: { data: AdvancedData }) {
  const extra = useMemo(() => parseDigestAdvanced(data.extra), [data.extra]);
  const now = useNow();
  if (!extra) return <p className={styles.quiet}>Reading…</p>;
  const { builtAt, path: emailPath } = extra.digestEmail;
  return (
    <div className={styles.view}>
      <FactList
        facts={[
          { term: "State file", value: "", copy: extra.stateFile },
          { term: "Log", value: "", copy: extra.logFile },
          { term: "Prompt", value: "written before each run · ", copy: extra.promptFile },
          {
            term: "Digest email",
            value: builtAt ? `built ${whenShort(builtAt, now)} · ` : "not built yet · ",
            copy: emailPath,
          },
          { term: "Announced keys", value: `${extra.announcedKeys} kept (${KEEP_DAYS} days)` },
          {
            term: "Assignment checker",
            value: `${extra.isCheckerConfigured ? "configured" : "not configured"} · ${CHECKER_RULE}`,
          },
        ]}
      />
      <LogTail lines={extra.logTail} label="Last log lines" />
    </div>
  );
}
