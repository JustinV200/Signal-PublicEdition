// The full mark block under a conversation's head: what happened, the room, when, who passed it
// on and what it means. Room and agent names are untrusted: each is a text node on its own
// labelled line, never part of one of our sentences.
import type { AgentNode, RoomMark } from "../../api";
import { RoomName } from "../../rooms";
import { agentLabel, findAgent, useStore } from "../../state";
import { useTicker } from "../../time";
import styles from "./mark.module.css";
import { blockWords, markTime } from "./markWords";
import { useRoomName } from "./useRoomName";

type Marked = Extract<RoomMark, { state: "marked" }>;

const CLOCK_MS = 60_000;
const SHORT_ID = 8;

/** The room by name, or what is known when it can't be named. */
function RoomValue({ room }: { room: string }) {
  const lookup = useRoomName(room);
  const short = room.slice(0, SHORT_ID);
  if (lookup.state === "gone") return `a room that's no longer on this PC (${short})`;
  if (lookup.state === "unknown") return `${short} (can't look up its name now)`;
  if (lookup.state === "reading") return `${short}…`;
  return (
    <>
      key {short} <RoomName name={lookup.name} />
    </>
  );
}

/** Room, since when, and the agent that passed it on. */
function MarkFacts({ mark }: { mark: Marked }) {
  const { state } = useStore();
  const now = useTicker(CLOCK_MS);
  const via = mark.cause === "agent" ? mark.via : null;
  const passer = findAgent(state.agents.tree, via);
  return (
    <dl className={styles.facts}>
      <dt>Room:</dt>
      <dd>{mark.room === null ? "Signal doesn't know which" : <RoomValue room={mark.room} />}</dd>
      <dt>Since:</dt>
      <dd>{markTime(mark.at, now) ?? "not known"}</dd>
      {via !== null && (
        <>
          <dt>Passed on by:</dt>
          <dd>{passer ? <bdi>{agentLabel(passer)}</bdi> : `${via} (no longer listed)`}</dd>
        </>
      )}
    </dl>
  );
}

/** Nothing for an unmarked agent. */
export function MarkBlock({ node }: { node: AgentNode }) {
  const { mark } = node;
  if (mark.state === "unmarked") return null;
  const { first, after } = blockWords(mark, node.role === "main");
  return (
    <div className={styles.block}>
      <p className={styles.first}>{first}</p>
      {mark.state === "marked" && <MarkFacts mark={mark} />}
      {after.map((words) => (
        <p key={words}>{words}</p>
      ))}
    </div>
  );
}
