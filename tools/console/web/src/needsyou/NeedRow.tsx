// One wait on Home's Needs you list: a checkbox, its ref and title, who it is from and how
// old, its detail, and its answer controls (with the `outside text` tag right beside them,
// where the owner decides). Titles, details and options are text only, whatever they hold.
import { useAgentCall } from "../agents";
import { answerNeed, markNeedsDone } from "../api";
import type { AnswerReply, BulkReply, NeedItem } from "../api";
import { askerName, useStore } from "../state";
import { formatRelative } from "../time";
import { Mark } from "../ui";
import { AnswerControls } from "./answer/AnswerControls";
import styles from "./needsyou.module.css";
import { priorityWords, whoWords } from "./words";

const OUTSIDE_TIP = "its text came from outside (mail, texts, invites)";

export interface NeedRowProps {
  item: NeedItem;
  now: number;
  isSelected: boolean;
  onToggle: (ref: string) => void;
  /** An answer was taken (the value is what was sent). */
  onAnswered: (item: NeedItem, reply: AnswerReply, value: string, agentName: string) => void;
  /** A single Done was taken. */
  onClosed: (reply: BulkReply) => void;
}

/** A list row for `item`. */
export function NeedRow({ item, now, isSelected, onToggle, onAnswered, onClosed }: NeedRowProps) {
  const { state } = useStore();
  const tree = state.agents.tree;
  const call = useAgentCall();
  const agentName = item.logger ? askerName(tree, item.logger) : "";
  const priority = priorityWords(item.priority);
  const age = item.at ? formatRelative(item.at, now) : "";
  const answer = (value: string) =>
    call.run(() =>
      answerNeed(item.ref, value).then((reply) => onAnswered(item, reply, value, agentName)),
    );
  const close = () => call.run(() => markNeedsDone([item.ref]).then(onClosed));

  return (
    <li className={styles.row}>
      <label className={styles.pick}>
        <input
          type="checkbox"
          checked={isSelected}
          onChange={() => onToggle(item.ref)}
          aria-label={`Select ${item.ref}`}
        />
      </label>
      <div className={styles.body}>
        <p className={styles.title} title={item.title}>
          <Mark shape="diamond" /> <code>{item.ref}</code> {item.title}
        </p>
        <p className={styles.meta}>
          {[whoWords(item, tree), age, priority].filter(Boolean).join(" · ")}
        </p>
        {item.detail && (
          <p className={styles.detail} title={item.detail}>
            {item.detail}
          </p>
        )}
        <div className={styles.answer}>
          {item.isUntrusted && (
            <span className={styles.outside} title={OUTSIDE_TIP}>
              outside text
            </span>
          )}
          <AnswerControls
            refName={item.ref}
            about={JSON.stringify([item.seq, item.title, item.detail])}
            ask={item.ask}
            isPending={call.isPending}
            onAnswer={answer}
            onDone={close}
          />
        </div>
        {call.error && (
          <p role="alert" className={styles.error}>
            <span>
              <Mark shape="cross" /> Not answered: {call.error}
            </span>
          </p>
        )}
      </div>
    </li>
  );
}
