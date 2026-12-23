// Ownership, mode, settings, the agent's access and the owner key on one room. Dev only.
import { rotatePlanData } from "./extras.mjs";
import { me, MODE_RANK, updateMember } from "../data/roles.mjs";

const HEAD_PARTS = ["list", "head", "members", "settings"];

function gone(ctx, room) {
  ctx.state.rooms = ctx.state.rooms.filter((r) => r !== room);
  ctx.changed(null, ["list"]);
}

// Hands the owner's role to `to`; you stay a manager or drop to member.
function handOver(ctx, room, to, stayManager) {
  const you = me(room);
  if (to) updateMember(room, to, { role: "owner" });
  updateMember(room, you.key, { role: stayManager ? "manager" : "member" });
  ctx.changed(room.id, HEAD_PARTS);
  return {};
}

// The earliest manager, else the longest-standing other member (contract Q13).
const successor = (room) => {
  const others = room.members.filter((m) => !m.you);
  return (others.find((m) => m.role === "manager") ?? others[0])?.key;
};

// Lowering caps everyone at once and raises nobody; raising waits for each member's opt-in
// (you made it, so yours is in).
function setMode(room, mode) {
  const rank = (name) => MODE_RANK.indexOf(name);
  const isRaise = rank(mode) > rank(room.mode);
  room.mode = mode;
  room.members = room.members.map((m) => {
    if (isRaise && !m.you) return { ...m, optedIn: false, optInText: `${m.name}: hasn't opted in` };
    if (!isRaise && rank(m.mode) < rank(mode)) return m;
    return { ...m, mode, optedIn: true, optInText: null };
  });
}

function edit(ctx, room, target, change) {
  Object.assign(target, change);
  ctx.changed(room.id, ["list", "head", "settings", "agent"]);
}

// One direction per call, merged here as the server does it.
function accessChange(access, body) {
  if (body.addPicks) return { toolPicks: [...new Set([...access.toolPicks, ...body.addPicks])] };
  if (body.removePicks)
    return { toolPicks: access.toolPicks.filter((pick) => !body.removePicks.includes(pick)) };
  return body.noTools ? { toolPicks: [] } : body;
}

// One part on or off with its content when sent, or nothing shared at all. Paths go in; names
// and sizes come back. Blank information is none (Amendment 6).
function reportChange(optIn, body) {
  if (body.nothing) return { ticked: [] };
  const { part, on, ...change } = body;
  const others = optIn.ticked.filter((name) => name !== part);
  const order = ["files", "information", "scripts"];
  change.ticked = order.filter((name) => (name === part ? on : others.includes(name)));
  if (change.files)
    change.files = change.files.map((path) => ({ name: path.split(/[\\/]/).pop(), size: 1000 }));
  if (change.information !== undefined) change.information = change.information.trim() || null;
  return change;
}

// A new owner-key code waits until it's saved with its key (Amendment 2).
function holdCode(ctx, room, code) {
  room.recovery = { code, key: ctx.state.newId() };
  ctx.changed(room.id, ["head"]);
  return { recoveryCode: code, recoveryKey: room.recovery.key };
}

export const ROOM_WRITES = {
  transfer: (ctx, room, body) => handOver(ctx, room, body.to, body.stayManager),
  "step-down": (ctx, room, body) => handOver(ctx, room, successor(room), body.stayManager),
  leave(ctx, room, body) {
    const deleted = body.deleteCopy === true;
    if (deleted) gone(ctx, room);
    else {
      // A kept copy stays in the list as `left` (Amendment 11).
      Object.assign(room, { standing: { state: "left" }, requests: [], shares: [] });
      ctx.changed(room.id, [...HEAD_PARTS, "shares"]);
    }
    return { deleted, words: "", also: [] };
  },
  end(ctx, room) {
    room.standing = { state: "ended", at: new Date().toISOString() };
    room.requests = [];
    ctx.changed(room.id, HEAD_PARTS);
    return { also: [] };
  },
  mode(ctx, room, body) {
    setMode(room, body.mode);
    ctx.changed(room.id, HEAD_PARTS);
    return { also: [] };
  },
  "opt-in"(ctx, room) {
    updateMember(room, me(room).key, { mode: room.mode, optedIn: true, optInText: null });
    ctx.changed(room.id, HEAD_PARTS);
    return {};
  },
  setting(ctx, room, body) {
    // A payer comes with the one the page showed; a stale window changes nothing.
    if (body.key === "payer" && JSON.stringify(body.was) !== JSON.stringify(room.settings.payer)) {
      const error = "The room changed since you checked. Check again.";
      return { status: 409, body: { error, code: "changed_meanwhile" } };
    }
    edit(ctx, room, body.key === "name" ? room : room.settings, { [body.key]: body.value });
    return { also: [] };
  },
  // Repeatable: only `recovery-saved` with the matching key clears the code.
  "recovery-code": (ctx, room) => ({
    recoveryCode: room.recovery?.code ?? null,
    recoveryKey: room.recovery?.key ?? null,
  }),
  "recovery-saved"(ctx, room, body) {
    if (room.recovery !== null && room.recovery.key === body.key) {
      room.recovery = null;
      ctx.changed(room.id, ["head"]);
    }
    return {};
  },
  "rotate-plan": () => ({ plan: rotatePlanData() }),
  rotate: (ctx, room) => holdCode(ctx, room, "ZYXW-VUTS-RQPN-MLKJ-HGFE-DCBA"),
  access(ctx, room, body) {
    edit(ctx, room, room.access, accessChange(room.access, body));
    return { access: room.access };
  },
  report(ctx, room, body) {
    edit(ctx, room, room.settings.optIn, reportChange(room.settings.optIn, body));
    return { optIn: room.settings.optIn };
  },
  email(ctx, room, body) {
    edit(ctx, room, room.settings, { email: body.email });
    return { email: body.email };
  },
  relay(ctx, room, body) {
    edit(ctx, room, room.settings.relay, { on: body.on, running: body.on });
    return { relay: room.settings.relay };
  },
  "dm-mode"(ctx, room, body) {
    edit(ctx, room, room.dm, { you: body.folder });
    const { you, them } = room.dm;
    return { folder: you && them, you, them };
  },
  "dm-end"(ctx, room, body) {
    edit(ctx, room, room.dm, { state: "ended", blocked: room.dm.blocked || body.block });
    return { ended: true, blocked: body.block };
  },
};
