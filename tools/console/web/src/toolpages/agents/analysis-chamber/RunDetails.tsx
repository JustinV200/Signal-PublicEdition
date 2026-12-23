// A run's Details block (ds3 agents spec 3): `analysis-chamber status <id>` read on open,
// shown as facts. Paths are text with a Copy button, never links; nothing the chamber
// wrote is rendered as markup.
import { useCallback, useEffect, useState } from "react";
import { getToolJson, partError } from "../../../api";
import type { PartError } from "../../../api";
import { CopyButton } from "../../../ui";
import { ListStateBlock } from "../../frame";
import styles from "../agents.module.css";
import { parseRunStatus } from "./parse";
import type { RunStatus } from "./parse";
import { createdWords, publishWords } from "./runWords";

/** The run route's path for one run. */
const runPath = (runId: string) =>
  `/api/tools/analysis-chamber/run?id=${encodeURIComponent(runId)}`;

/** A path as text with its Copy button. */
function PathFact({ path }: { path: string }) {
  return (
    <>
      <code>{path}</code>
      <CopyButton text={path} />
    </>
  );
}

/** The block for run `runId`. */
export function RunDetails({
  runId,
  isPersonal,
  runState,
}: {
  runId: string;
  isPersonal: boolean;
  /** The run's list status (`failed`, `done`, ...), for the Publish words. */
  runState: string;
}) {
  const [status, setStatus] = useState<RunStatus | null>(null);
  const [error, setError] = useState<PartError | null>(null);
  // The day words (`today`) are worked out once, when Details opens.
  const [openedAt] = useState(Date.now);

  const read = useCallback(() => {
    getToolJson(runPath(runId))
      .then((raw) => {
        const parsed = parseRunStatus(raw);
        if (parsed) setStatus(parsed);
        else setError(partError("the console sent a run status it couldn't read"));
      })
      .catch((failure: unknown) =>
        setError(partError(failure instanceof Error ? failure.message : String(failure))),
      );
  }, [runId]);

  useEffect(read, [read]);
  const retry = () => {
    setError(null);
    read();
  };

  if (error) {
    return <ListStateBlock kind="error" name={`run ${runId}`} error={error} onCheckAgain={retry} />;
  }
  if (!status) return <ListStateBlock kind="loading" name={`run ${runId}`} />;
  return (
    <dl className={`panel ${styles.facts} ${styles.detail}`}>
      <dt>Created</dt>
      <dd>{status.createdAt ? createdWords(status.createdAt, openedAt) : "not known"}</dd>
      <dt>Sources</dt>
      <dd>{status.sourcesCount} sources</dd>
      <dt>Report</dt>
      <dd>{status.reportFormat ?? "not chosen yet"}</dd>
      {status.outputs.map((output) => (
        <Output key={output.name} name={output.name} path={output.path} />
      ))}
      {status.runFolder && (
        <>
          <dt>Run folder</dt>
          <dd>
            <PathFact path={status.runFolder} />
          </dd>
        </>
      )}
      {status.lastError && (
        <>
          <dt>Last error</dt>
          <dd>{status.lastError}</dd>
        </>
      )}
      <dt>Publish</dt>
      <dd>{publishWords({ isPersonal, status: runState, isPublishable: status.isPublishable })}</dd>
    </dl>
  );
}

/** One output: its name, its path and Copy. */
function Output({ name, path }: { name: string; path: string }) {
  return (
    <>
      <dt>Output</dt>
      <dd>
        {name} · <PathFact path={path} />
      </dd>
    </>
  );
}
