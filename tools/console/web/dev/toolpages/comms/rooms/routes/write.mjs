// The rooms mock's POST routes (contract 4.4): which handler, and the refusals a state adds
// before it (not built, the desktop dialog). Dev only.
import * as page from "../data/page.mjs";
import { me } from "../data/roles.mjs";
import { BUSY, DENIED, DIALOG_BUSY, NOT_BUILT } from "../data/scenarios.mjs";
import { EXTRA_WRITES, unshown } from "../writes/extras.mjs";
import { JOIN_WRITES, PENDING_WRITES } from "../writes/join.mjs";
import { MEMBER_WRITES } from "../writes/members.mjs";
import { ROOM_WRITES } from "../writes/room.mjs";
import { THREAD_WRITES } from "../writes/thread.mjs";
import { NO_ROOM, ROOM_PATH } from "./read.mjs";

const WRITES = { ...MEMBER_WRITES, ...ROOM_WRITES, ...THREAD_WRITES, ...EXTRA_WRITES };
// Tool picks that need no dialog.
const QUIET_PICKS = ["Read", "Glob", "Grep", "Write", "Edit", "WebSearch"];
// The routes with a desktop dialog (contract part 5 and Amendments 3, 5, 6), and when.
const DIALOGS = {
  kick: () => true,
  promote: () => true,
  demote: () => true,
  transfer: () => true,
  "step-down": () => true,
  leave: (body, room) => me(room).role === "owner" || body.deleteCopy === true,
  end: () => true,
  mode: () => true,
  rotate: () => true,
  access: (body) =>
    body.fullAuto === true ||
    body.contribute === true ||
    (body.addPicks ?? []).some((pick) => !QUIET_PICKS.includes(pick)),
  "skill-approve": () => true,
  "skill-auto": (body) => body.on === true,
  "share-answer": (body) => body.allow === true,
  "deletes-send": () => true,
  "repo-link": () => true,
  "repo-rules": (body) => body.shared !== false,
};
// Planned or gap routes (contract part 3): refused in `--rooms not-built`.
const UNBUILT = new Set(
  [
    "ask compact clear stop agent-info access suggest rotate-plan rotate email relay-limits",
    "share-review share-answer share-refuse-all share-setting recovery-saved",
    "deletes-send deletes-restore",
  ]
    .join(" ")
    .split(" "),
);

const isUnbuilt = (ctx, verb) => ctx.state.scenario === "not-built" && UNBUILT.has(verb);

function dialogRefusal(ctx, verb, body, room) {
  if (!DIALOGS[verb]?.(body, room)) return null;
  if (ctx.state.scenario === "busy-dialog") return DIALOG_BUSY;
  return ctx.state.scenario === "denied-dialog" ? { denied: DENIED } : null;
}

/** A write's answer: what it adds, a refusal, or null for no such route. */
export function write(ctx, path, body) {
  const rest = path.slice("/api/rooms/".length);
  if (Object.hasOwn(JOIN_WRITES, rest))
    return isUnbuilt(ctx, rest) ? NOT_BUILT : JOIN_WRITES[rest](ctx, body);
  const match = ROOM_PATH.exec(path);
  if (!match?.[2]) return null;
  const [, id, verb] = match;
  if (Object.hasOwn(PENDING_WRITES, verb)) {
    const join = ctx.state.joins.find((j) => j.room === id);
    return join ? PENDING_WRITES[verb](ctx, join, body) : NO_ROOM;
  }
  const room = ctx.state.rooms.find((r) => r.id === id);
  if (verb === "preview") return room ? page.preview(room, body.op) : NO_ROOM;
  if (!Object.hasOwn(WRITES, verb)) return null;
  if (!room) return NO_ROOM;
  if (isUnbuilt(ctx, verb)) return NOT_BUILT;
  if (ctx.state.scenario === "busy-daemon") return BUSY;
  return (
    unshown(ctx, room, verb, body) ??
    dialogRefusal(ctx, verb, body, room) ??
    WRITES[verb](ctx, room, body)
  );
}
