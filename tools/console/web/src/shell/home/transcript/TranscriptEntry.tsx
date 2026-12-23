// One step of a subagent's transcript. Every string in it came from the subagent's log (it can
// hold anything the subagent read), so each one is a React text child inside `pre` or `p`:
// never HTML, never markdown, never a link. Long lines wrap; nothing scrolls sideways.
import type { ReactNode } from "react";
import type { TranscriptEntry as Entry } from "../../../api";
import { formatClockSeconds } from "../../../time";
import { Mark } from "../../../ui";
import styles from "./transcript.module.css";
import { ENTRY_LABELS, resultSummary, toolCallLabel } from "./transcriptWords";

interface TranscriptEntryProps {
  entry: Entry;
  /** The last thing a finished subagent said: labelled `Final report`. */
  isFinalReport?: boolean;
}

/** One `li`: its label (words, with a shape for the ones that need a second cue) and its text. */
export function TranscriptEntry({ entry, isFinalReport = false }: TranscriptEntryProps) {
  const time = entry.at ? (
    <time className={styles.time} dateTime={entry.at}>
      {formatClockSeconds(entry.at)}
    </time>
  ) : null;
  if (entry.kind === "tool_result") {
    return (
      <li className={styles.entry}>
        <details className={styles.result}>
          <summary className={entry.isError ? styles.errorSummary : undefined}>
            {entry.isError && <Mark shape="cross" />}
            {resultSummary(entry.text, entry.isError)}
            {time}
          </summary>
          <pre className={styles.text}>{entry.text}</pre>
        </details>
      </li>
    );
  }
  const head = (label: string, mark?: ReactNode) => (
    <div className={styles.entryHead}>
      <span className={styles.label}>
        {mark}
        {label}
      </span>
      {time}
    </div>
  );
  if (entry.kind === "tool_call") {
    return (
      <li className={styles.entry}>
        {head(toolCallLabel(entry.name), <Mark shape="triangle" />)}
        <pre className={`${styles.text} ${styles.mono}`}>{entry.input}</pre>
      </li>
    );
  }
  const label =
    entry.kind === "prompt"
      ? ENTRY_LABELS.prompt
      : isFinalReport
        ? ENTRY_LABELS.finalReport
        : ENTRY_LABELS.text;
  const mark =
    entry.kind === "prompt" ? (
      <Mark shape="bubble" />
    ) : isFinalReport ? (
      <Mark shape="check" />
    ) : null;
  return (
    <li className={styles.entry}>
      {head(label, mark)}
      <p className={styles.text}>{entry.text}</p>
    </li>
  );
}
