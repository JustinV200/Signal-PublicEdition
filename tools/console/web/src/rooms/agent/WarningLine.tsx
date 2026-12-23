// One overlap or conflict warning: who on the first line, what on the second. Paths, branch and
// repo are other people's words, each in its own element. Part of rooms/agent (U45 uses it too).
import { Fragment } from "react";
import type { CodeWarning } from "../../api/rooms";
import { visiblePath } from "../../ui";
import look from "../look/look.module.css";
import { SaidName } from "../said";
import { plainName } from "../words/roomWords";
import styles from "./agent.module.css";

const PATHS_MAX = 3;
/** The key the console gives a member it can't look up. */
const UNKNOWN_KEY = "unknown";

export interface WarningLineProps {
  warning: CodeWarning;
  repoName: string | null;
}

/** `a, b and 2 more`; after a cut list no number is true. */
function Paths({ paths, morePaths }: Pick<CodeWarning, "paths" | "morePaths">) {
  if (paths.length === 0) return "the same files";
  const rest = paths.length - PATHS_MAX;
  return (
    <>
      {paths.slice(0, PATHS_MAX).map((path, at) => (
        <Fragment key={at}>
          {at > 0 && ", "}
          <code>{visiblePath(path)}</code>
        </Fragment>
      ))}
      {morePaths ? " and more" : rest > 0 && ` and ${rest} more`}
    </>
  );
}

function Who({ who }: { who: CodeWarning["who"] }) {
  if (!who) return "main";
  if (who.key === UNKNOWN_KEY) return "someone who can't be looked up any more";
  return <SaidName who={who} />;
}

/** The warning's two lines. */
export function WarningLine({ warning, repoName }: WarningLineProps) {
  const { kind, who, branch } = warning;
  const isConflict = kind === "conflict";
  // A conflict with main says only which files.
  const verb = who === null && isConflict ? "" : isConflict ? "both change " : "both touch ";
  return (
    <div className={styles.warning}>
      <div className={look.warn}>
        {isConflict ? "✕ Conflict with " : "! Overlap with "}
        <Who who={who} />
      </div>
      <div className={look.hint}>
        {warning.paths.length === 0 ? "both changed " : verb}
        <Paths paths={warning.paths} morePaths={warning.morePaths} />
        {repoName !== null && (
          <>
            {" in "}
            <bdi>{plainName(repoName)}</bdi>
            {branch !== null && (
              <>
                {" ("}
                <code>{visiblePath(branch)}</code>)
              </>
            )}
          </>
        )}
      </div>
    </div>
  );
}
