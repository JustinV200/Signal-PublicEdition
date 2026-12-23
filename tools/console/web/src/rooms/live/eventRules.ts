// What a live event does to an open room's snapshot: which parts to read again, and what
// presence patches without a read.
import type { RoomChangedPart, RoomEvent } from "../../api/rooms";
import type { PartName, RoomSnapshot } from "./roomReads";

/** `head` or a detail part. */
export type ReadName = "head" | PartName;

const READS: Record<RoomChangedPart, readonly ReadName[]> = {
  head: ["head"],
  members: ["members", "history", "reports"],
  codes: ["codes"],
  files: ["files"],
  agent: ["agent"],
  skills: ["skills"],
  settings: ["settings"],
  code: ["code"],
  shares: ["shares"],
  // The list and the threads are read elsewhere.
  list: [],
  thread: [],
};

/** What a `room.changed` with these parts makes stale. */
export function partsFor(parts: readonly RoomChangedPart[]): ReadName[] {
  return [...new Set(parts.flatMap((part) => READS[part] ?? []))];
}

type Presence = Extract<RoomEvent, { type: "room.presence" }>["data"]["members"];

/** The snapshot with who is online applied; unchanged parts keep their identity. */
export function applyPresence(snapshot: RoomSnapshot, members: Presence): RoomSnapshot {
  let { head } = snapshot;
  const online = members.filter((member) => member.online).length;
  if (head.data && head.data.online !== null && head.data.online !== online) {
    head = { ...head, data: { ...head.data, online } };
  }
  // An open direct message shows the one other person; nobody else's is shown as online.
  const dm = head.data?.dm;
  const other = dm?.state === "open" ? members.find((m) => m.key === dm.person.key) : undefined;
  if (dm && other && (dm.online !== other.online || dm.lastSeen !== other.lastSeen)) {
    const patchedDm = { ...dm, online: other.online, lastSeen: other.lastSeen };
    head = { ...head, data: { ...head.data!, dm: patchedDm } };
  }
  const part = snapshot.parts.members;
  if (!part?.data) return head === snapshot.head ? snapshot : { ...snapshot, head };
  const byKey = new Map(members.map((member) => [member.key, member]));
  const rows = part.data.members.map((row) => {
    const now = byKey.get(row.key);
    return now ? { ...row, online: now.online, lastSeen: now.lastSeen } : row;
  });
  const patched = { ...part, data: { ...part.data, members: rows } };
  return { ...snapshot, head, parts: { ...snapshot.parts, members: patched } };
}
