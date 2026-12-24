// The three rows Home's sheet shows in place of the conversation while a subagent's transcript
// is open: its head (title, chip, state, `of <manager>`, Back), the body (the live transcript,
// or a sentence when the subagent is gone) and the read-only foot where the composer was.
// A subagent can't be messaged: the foot says so and offers its manager instead.
import { useEffect, useRef } from "react";
import type { AgentNode, SubagentNode } from "../../../api";
import { StateLabel, subagentContext, subagentStateLook } from "../../../agents";
import { useCopyContext } from "../../../context";
import { agentLabel } from "../../../state";
import { Button } from "../../../ui";
import { TranscriptList } from "./TranscriptList";
import styles from "./transcript.module.css";
import {
  errorWords,
  GONE_WORDS,
  LOADING_WORDS,
  MISSING_WORDS,
  ofManagerWords,
  READ_ONLY_CHIP,
  readOnlyWords,
} from "./transcriptWords";
import { useTranscript } from "./useTranscript";

interface OpenProps {
  manager: AgentNode;
  sub: SubagentNode;
}

/** The head. `Back to <manager>` shows that manager's chat and closes the view. */
export function SubagentHead({ manager, sub, onBack }: OpenProps & { onBack: () => void }) {
  const titleRef = useRef<HTMLHeadingElement>(null);
  // Opening moves focus here, so a screen reader starts at the title and Tab reaches Back.
  useEffect(() => titleRef.current?.focus(), []);
  const name = agentLabel(manager);
  const context = useCopyContext(() => subagentContext(manager, sub));
  return (
    <header className={styles.head} onContextMenu={context.onContextMenu}>
      {context.menu}
      <div className={styles.headTitle}>
        <h1 ref={titleRef} tabIndex={-1}>
          {sub.description || sub.kind}
        </h1>
        <p className={styles.meta}>
          <span className={styles.chip}>{READ_ONLY_CHIP}</span>
          <span>{sub.kind}</span>
          <StateLabel look={subagentStateLook(sub.state)} />
          <span>{ofManagerWords(name)}</span>
        </p>
      </div>
      <Button onClick={onBack}>{`Back to ${name}`}</Button>
    </header>
  );
}

/** The head when the subagent or its manager has left the tree. */
export function GoneHead() {
  return (
    <header className={styles.head}>
      <div className={styles.headTitle}>
        <h1>Subagent</h1>
        <p className={styles.meta}>
          <span className={styles.chip}>{READ_ONLY_CHIP}</span>
        </p>
      </div>
    </header>
  );
}

/** The transcript for a subagent still in the tree; mount it with a key of both ids. */
function LiveBody({ manager, sub }: OpenProps) {
  const handle = useTranscript(manager.id, sub.id, sub.state === "running");
  const { phase, error } = handle.view;
  if (phase === "ready")
    return <TranscriptList handle={handle} sub={sub} isRunning={sub.state === "running"} />;
  const isRunning = sub.state === "running";
  return (
    <div className={styles.note}>
      {error ? (
        <p role="alert">
          {errorWords(error, isRunning)}
          {!isRunning && <Button onClick={handle.retry}>Try again</Button>}
        </p>
      ) : (
        <p role="status">{phase === "missing" ? MISSING_WORDS : LOADING_WORDS}</p>
      )}
    </div>
  );
}

/** The body: the live transcript, or the gone sentence with `Back to Main`. */
export function TranscriptBody({
  open,
  onBackToMain,
}: {
  open: OpenProps | null;
  onBackToMain: () => void;
}) {
  if (!open)
    return (
      <div className={styles.note}>
        <p role="status">{GONE_WORDS}</p>
        <Button onClick={onBackToMain}>Back to Main</Button>
      </div>
    );
  return (
    <div className={styles.view}>
      <LiveBody key={`${open.manager.id}/${open.sub.id}`} manager={open.manager} sub={open.sub} />
    </div>
  );
}

/** The foot: read-only, with the way to the manager's composer. */
export function ReadOnlyFoot({
  manager,
  onMessage,
}: {
  manager: AgentNode;
  onMessage: () => void;
}) {
  const name = agentLabel(manager);
  return (
    <footer className={styles.foot}>
      <p>{readOnlyWords(name)}</p>
      <Button onClick={onMessage}>{`Message ${name}`}</Button>
    </footer>
  );
}
