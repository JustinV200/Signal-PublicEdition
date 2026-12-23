// One hold per room while a vote is on its way to the screen. A voted request leaves and the next
// card moves into its place, so until the room's data shows the vote, plus a moment, no card in
// that room can send one: a second press must not sign for someone else.
import { useEffect, useReducer } from "react";
import type { JoinRequest, RoomHead } from "../../../../api/rooms";
import { createHeldStore } from "../../../../rooms";

/** After the data shows the vote, long enough for a second press to have landed on nothing. */
export const SETTLE_MS = 1000;
/** How long good reads may go without showing a sent vote before the hold gives up. */
export const GIVE_UP_MS = 30_000;

export interface VoteHold {
  request: string;
  /** How the request looked when the button was pressed. */
  before: string;
  /** The list on screen then: another one means the room was read again. */
  list: unknown;
  /**
   * `unsure`: no answer says whether it went, so any new read ends the hold. `unshown`: the
   * vote was sent but good reads never showed it; nothing is held, and the card says to check.
   */
  phase: "sending" | "sent" | "unsure" | "unshown";
  /** Since when reads have been good without showing the vote; null while they aren't. */
  since: number | null;
}

const holds = createHeldStore<VoteHold>();

/** What a vote changes about a request; `gone` once it has left the list. */
export function signature(requests: readonly JoinRequest[], id: string): string {
  const request = requests.find((row) => row.id === id);
  if (!request) return "gone";
  return [request.youCanVote, ...request.waitingOn.map((who) => who.key)].join(" ");
}

/** Takes the room's hold for this request; false when a vote already has it. */
export function takeHold(room: RoomHead, request: JoinRequest): boolean {
  const held = holds.get(room.id);
  if (held && held.phase !== "unshown") return false;
  const before = signature([request], request.id);
  const list = room.requests;
  holds.set(room.id, { request: request.id, before, list, phase: "sending", since: null });
  return true;
}

/** The daemon answered: `refused` frees the room at once, the others wait for the data. */
export function answerHold(room: string, answer: "sent" | "unsure" | "refused"): void {
  const hold = holds.get(room);
  if (!hold) return;
  if (answer === "refused") holds.clear(room);
  else holds.set(room, { ...hold, phase: answer });
}

/** Whether the data on screen has caught up. A list that couldn't be checked never has. */
function hasLanded(hold: VoteHold, requests: JoinRequest[] | null): boolean {
  if (requests === null || hold.phase === "sending") return false;
  if (hold.phase === "unsure") return requests !== hold.list;
  return signature(requests, hold.request) !== hold.before;
}

const settling = new WeakSet<VoteHold>();

/** A sent vote's hold after a read, `now` being the time: see `since` and `unshown`. */
export function clockHold(hold: VoteHold, isReadGood: boolean, now: number): VoteHold {
  if (hold.phase !== "sent") return hold;
  if (!isReadGood) return hold.since === null ? hold : { ...hold, since: null };
  if (hold.since === null) return { ...hold, since: now };
  return now - hold.since >= GIVE_UP_MS ? { ...hold, phase: "unshown" } : hold;
}

/**
 * Runs the give-up clock. Only request cards call it: they all get the same `isStale`, and one
 * is on screen as long as its request isn't shown as voted.
 */
export function useGiveUp(room: RoomHead, isStale = false): void {
  const hold = holds.use(room.id);
  const [, wake] = useReducer((count: number) => count + 1, 0);
  // After every render: a new read is a new `room`.
  useEffect(() => {
    if (hold?.phase !== "sent" || hasLanded(hold, room.requests)) return;
    const isReadGood = !isStale && room.requests !== null && room.requests !== hold.list;
    const next = clockHold(hold, isReadGood, Date.now());
    if (next !== hold) return holds.set(room.id, next);
    if (next.since === null) return;
    const timer = setTimeout(wake, next.since + GIVE_UP_MS - Date.now());
    return () => clearTimeout(timer);
  });
}

/** The vote that was given up on, for its card to say; null without one. */
export function useUnshownVote(room: RoomHead): VoteHold | null {
  const hold = holds.use(room.id);
  return hold?.phase === "unshown" ? hold : null;
}

/** The room's hold, null when its cards may vote. Every card that can send uses this. */
export function useVoteHold(room: RoomHead): VoteHold | null {
  const hold = holds.use(room.id);
  const landed = hold !== null && hasLanded(hold, room.requests);
  useEffect(() => {
    if (!hold || !landed || settling.has(hold)) return;
    settling.add(hold);
    // Not cancelled on unmount: the voted card is usually the one that goes.
    setTimeout(() => {
      if (holds.get(room.id) === hold) holds.clear(room.id);
    }, SETTLE_MS);
  }, [hold, landed, room.id]);
  return hold?.phase === "unshown" ? null : hold;
}
