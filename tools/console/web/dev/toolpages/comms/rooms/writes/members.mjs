// Votes, codes, invites, grants and roles on one room. Dev only.
import { PEOPLE, presence } from "../data/parts.mjs";
import { me, updateMember } from "../data/roles.mjs";

const PEOPLE_PARTS = ["head", "members", "list"];

// A change about Jo changes something else too, so the pictures show both (Amendment 32).
const alsoFor = (key) => (key === PEOPLE.jo.key ? [`${PEOPLE.jo.keyShort} lost a grant.`] : []);

function update(ctx, room, key, change) {
  updateMember(room, key, change);
  ctx.changed(room.id, PEOPLE_PARTS);
  return { also: alsoFor(key) };
}

// The vote is decided: the request goes, and an approved joiner becomes a member.
function settle(room, request, isIn) {
  room.requests = room.requests.filter((r) => r !== request);
  if (!isIn) return;
  const joined = { ...request.joiner, you: false, ...presence(request.joiner) };
  const rights = { grants: [], powers: [], mode: room.mode, optedIn: true, optInText: null };
  room.members.push({ ...joined, ...rights });
}

export const MEMBER_WRITES = {
  vote(ctx, room, body) {
    const request = room.requests.find((r) => r.id === body.request);
    if (!request) return {};
    if (body.choice === "approve") {
      const you = me(room);
      request.approved = [...request.approved, you];
      request.waitingOn = request.waitingOn.filter((who) => who.key !== you.key);
      request.youCanVote = false;
    }
    // Still waiting on someone: only your vote is in.
    if (body.choice !== "approve" || request.waitingOn.length === 0)
      settle(room, request, body.choice !== "deny");
    ctx.changed(room.id, PEOPLE_PARTS);
    return {};
  },
  "code-create"(ctx, room, body) {
    const codeId = ctx.state.newId();
    const expiresAt = new Date(Date.now() + body.expiresIn * 1000).toISOString();
    const publicPart = "KMRTW";
    room.codes.push({
      id: codeId,
      author: PEOPLE.you,
      publicPart,
      openHere: true,
      failed: 0,
      expiresAt,
      secondsLeft: body.expiresIn,
      uses: null,
    });
    ctx.changed(room.id, ["codes"]);
    return { code: `${publicPart}-FGHJKM`, codeId, publicPart, expiresAt };
  },
  "code-revoke"(ctx, room, body) {
    room.codes = room.codes.filter((c) => c.id !== body.codeId);
    ctx.changed(room.id, ["codes"]);
    return {};
  },
  invite: () => ({ delivered: true }),
  suggest: () => ({}),
  grants: (ctx, room, body) => update(ctx, room, body.member, { grants: body.grants }),
  powers: (ctx, room, body) => update(ctx, room, body.member, { powers: body.powers }),
  kick(ctx, room, body) {
    const gone = room.members.find((m) => m.key === body.member);
    if (gone) room.kicked.push(gone);
    room.members = room.members.filter((m) => m !== gone);
    ctx.changed(room.id, PEOPLE_PARTS);
    return { also: alsoFor(body.member) };
  },
  reinstate(ctx, room, body) {
    const back = room.kicked.find((m) => m.key === body.member);
    if (back) room.members.push(back);
    room.kicked = room.kicked.filter((m) => m !== back);
    ctx.changed(room.id, PEOPLE_PARTS);
    return { also: alsoFor(body.member) };
  },
  promote: (ctx, room, body) => update(ctx, room, body.member, { role: "manager" }),
  demote: (ctx, room, body) => update(ctx, room, body.member, { role: "member" }),
};
