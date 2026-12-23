// One agenda row (ds4 comms spec 2): the time column (with `now` or `ended` for today's
// rows), the title in 600 with its calendar, the flags as words, and for an unanswered
// invite `Ask Main` and a caption. Titles and calendar names are other people's text.
import { StateTag, AskMain } from "../shared";
import type { ListState } from "../../frame";
import { eventTiming, inviteAskText, whenWords } from "./agendaWords";
import type { AgendaEvent, Invite } from "./parse";
import styles from "./calendar.module.css";

const INVITE_LOOKS: Record<
  Invite,
  { shape: "diamond" | "check" | "cross" | "half"; word: string }
> = {
  needsAction: { shape: "diamond", word: "invite: needs your answer" },
  accepted: { shape: "check", word: "accepted" },
  declined: { shape: "cross", word: "declined" },
  tentative: { shape: "half", word: "tentative" },
};

const CAPTION =
  "Main can answer it for you (accept, decline or tentative); answering asks you on this PC first.";

interface EventRowProps {
  event: AgendaEvent;
  /** Epoch ms of now. */
  now: number;
  state: ListState;
}

/** The row for `event`. */
export function EventRow({ event, now, state }: EventRowProps) {
  const timing = eventTiming(event, now);
  const isUnanswered = event.invite === "needsAction";
  const flags = [
    event.invite && (
      <StateTag
        key="invite"
        shape={INVITE_LOOKS[event.invite].shape}
        word={INVITE_LOOKS[event.invite].word}
        isStrong={isUnanswered}
      />
    ),
    event.recurring && <span key="repeats">repeats</span>,
    event.mine && <span key="mine">added by Signal</span>,
  ].filter(Boolean);
  return (
    <li className={timing === "ended" ? `${styles.event} ${styles.ended}` : styles.event}>
      <span className={styles.when}>
        {whenWords(event)}
        {timing === "now" && <StateTag shape="triangle" word="now" isStrong />}
        {timing === "ended" && <span>ended</span>}
      </span>
      <span>
        <span className={styles.title} title={event.title}>
          {event.title}
        </span>
        <span className={styles.calendar}>{event.calendar}</span>
      </span>
      {isUnanswered && (
        <span className={styles.acts}>
          <AskMain state={state} text={inviteAskText(event, now)} />
        </span>
      )}
      {flags.length > 0 && <span className={styles.flags}>{flags}</span>}
      {isUnanswered && <span className={styles.caption}>{CAPTION}</span>}
    </li>
  );
}
