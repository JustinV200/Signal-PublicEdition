// The head over the agent thread: the model, how full the thread is, when it was last compacted
// and cleared, whose PC runs asks, and what went wrong. Each piece shows only when known.
// Part of rooms/agent.
import type { AgentPart, Member, Person, RoomHead, RoomMessage } from "../../api/rooms";
import { toMs } from "../../time";
import { Button, Mark, visiblePath } from "../../ui";
import type { PartView } from "../live/roomReads";
import { refreshRoom } from "../live/useRoomReads";
import look from "../look/look.module.css";
import { saidWhen } from "../said";
import { PlainWords } from "../said/PlainWords";
import styles from "./agent.module.css";
import { PayerWords } from "./PayerWords";

/** A model's id is cut past this. */
const MODEL_CHARS = 40;

export interface AgentHeadProps {
  room: RoomHead;
  part: PartView<AgentPart>;
  members: readonly Member[] | null;
  kicked: readonly Person[];
  now: number;
  /** The agent thread; null until it's read. */
  messages: readonly RoomMessage[] | null;
}

/**
 * Whether the thread's fill is from after the last Compact and Clear. The daemon saves it only as
 * a run starts on this PC, so it is known to be once a reply of yours answers a later ask.
 */
function isFillCurrent(data: AgentPart, messages: AgentHeadProps["messages"], you: string) {
  const cut = Math.max(toMs(data.lastCompact ?? ""), toMs(data.lastClear ?? ""));
  if (cut === 0) return true;
  const later = new Set(
    messages?.filter((one) => one.kind === "ask" && toMs(one.at) > cut).map((one) => one.hash),
  );
  return !!messages?.some(
    (one) => one.kind === "reply" && one.author === you && later.has(one.ask ?? ""),
  );
}

/** The first line's pieces after `Room agent`. */
function Facts({ data, pct, now }: { data: AgentPart; pct: number | null; now: number }) {
  const { model, lastCompact, lastClear } = data;
  const shown = model && visiblePath(model.slice(0, MODEL_CHARS));
  return (
    <>
      {shown && (
        <>
          {" · "}
          <code>{shown}</code>
        </>
      )}
      {pct !== null && (
        <>
          {" · "}thread {pct}% full <meter aria-hidden="true" max={100} value={pct} />
        </>
      )}
      {lastCompact && ` · compacted ${saidWhen(lastCompact, now)}`}
      {lastClear && ` · cleared ${saidWhen(lastClear, now)}`}
    </>
  );
}

export function AgentHead({ room, part, members, kicked, now, messages }: AgentHeadProps) {
  const { data, error } = part;
  const pct = data && isFillCurrent(data, messages, room.you.key) ? data.threadPct : null;
  const isUnread = !data && error !== null && error.code !== "not_built";
  const retry = <Button onClick={() => refreshRoom(room.id, ["agent"])}>Check again</Button>;
  if (isUnread) {
    return (
      <p className={look.line} role="alert">
        ? Couldn&apos;t check the room agent: {error.error}
        {retry}
      </p>
    );
  }
  return (
    <div className={styles.head}>
      {data && error && error.code !== "not_built" && (
        <p className={look.line} role="status">
          <Mark shape="half" /> Not updating: {error.error}
          {retry}
        </p>
      )}
      <p>
        <strong>Room agent</strong>
        {data && <Facts data={data} pct={pct} now={now} />}
      </p>
      {data && (
        <p className={look.hint}>
          <PayerWords payer={data.payer} members={members} kicked={kicked} you={room.you} />
        </p>
      )}
      {data?.lastError && (
        <>
          <p className={look.hint}>! The room agent&apos;s last error:</p>
          <PlainWords text={data.lastError} />
        </>
      )}
      {data && !data.enabled && (
        <p className={look.line}>
          <Mark shape="square" /> The room agent is off here.
        </p>
      )}
    </div>
  );
}
