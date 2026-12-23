// Room skills, files, linked repos and waiting shares on one room. Dev only.
import { skillReview } from "../data/page.mjs";
import { createHash } from "node:crypto";
import { hex, history } from "../data/parts.mjs";

export const SHARE_TEXT = "Shared notes from the agent.\nSecond line.\n";
export const sha256 = (bytes) => createHash("sha256").update(bytes).digest("hex");
export const shareBytes = (share) => {
  if (share.name === "hidden.txt") return Buffer.from("see\u200Bn text\n");
  return share.name.endsWith(".txt") ? Buffer.from(SHARE_TEXT) : Buffer.alloc(share.size);
};
// Text only when every character shows: no controls, bidi or zero-width (Amendment 5).
const shownText = (share) => {
  const text = shareBytes(share).toString("utf8");
  return share.name.endsWith(".txt") && !/[^\P{C}\t\r\n]/u.test(text) ? text : null;
};

export const rotatePlanData = () => ({
  parent: hex("9a9a"),
  // Only what counted can be voided.
  voids: history().filter((row) => row.dropped === null),
  rejected: 0,
  mustPick: false,
  branches: [],
  checkedWith: ["Sam Reyes"],
  notChecked: ["Jo Park"],
});

const INCOMPLETE = {
  status: 409,
  body: { error: "This review isn't complete, so it can't be approved.", code: "refused" },
};

const notShown = (error) => ({ status: 409, body: { error, code: "not_shown" } });

/** The refusal of an approval for something that wasn't opened; checked before any dialog. */
export function unshown(ctx, room, verb, body) {
  if (verb === "skill-approve") {
    if (!ctx.shown.has(`${room.id} skill ${body.name}`)) return notShown("Review the skill first.");
    // An incomplete review has no digest and can't be approved (Amendment 8).
    if (!skillReview(room, body.name).digest) return INCOMPLETE;
  }
  const isYes = verb === "share-answer" && body.allow === true;
  if (isYes && ctx.shown.get(`${room.id} ${body.share}`) !== body.sha256)
    return notShown("Look at the file first.");
  return null;
}

function setSkill(ctx, room, name, state) {
  room.skills.skills = room.skills.skills.map((s) => (s.name === name ? { ...s, state } : s));
  ctx.changed(room.id, ["skills"]);
  return {};
}

function dropShare(ctx, room, id) {
  room.shares = room.shares.filter((s) => s.id !== id);
  ctx.changed(room.id, ["shares", "head", "list"]);
}

export const EXTRA_WRITES = {
  "skill-approve"(ctx, room, body) {
    if (ctx.state.scenario !== "skill-changed") return setSkill(ctx, room, body.name, "approved");
    // Someone changed it while you read: the refusal carries the skill as it is now.
    const review = { ...skillReview(room, body.name), digest: hex("5cff") };
    // The room's list moves on with it, as the daemon's would.
    room.skills.skills = room.skills.skills.map((s) =>
      s.name === body.name ? { ...s, state: "changed", digest: review.digest } : s,
    );
    ctx.changed(room.id, ["skills"]);
    const error = "The skill changed since you reviewed it. Review it again.";
    return { status: 409, body: { error, code: "skill_changed", review } };
  },
  // Under automatic approval it still runs, as the daemon lists it.
  "skill-unapprove": (ctx, room, body) =>
    setSkill(ctx, room, body.name, room.skills.autoApprove ? "auto_approved" : "not_approved"),
  "skill-auto"(ctx, room, body) {
    room.skills.autoApprove = body.on === true;
    ctx.changed(room.id, ["skills"]);
    return { autoApprove: room.skills.autoApprove };
  },
  "skill-import"(ctx, room, body) {
    if (ctx.state.scenario === "skill-taken" && body.replace !== true) {
      const error = "This room already has a skill with this name.";
      return { status: 409, body: { error, code: "skill_taken" } };
    }
    const imported = { name: body.name, digest: body.digest, description: "Imported." };
    const facts = { fileCount: 1, totalBytes: 40, state: "approved", problem: null };
    room.skills.skills = [
      ...room.skills.skills.filter((s) => s.name !== body.name),
      { ...imported, ...facts },
    ];
    ctx.changed(room.id, ["skills"]);
    return {};
  },
  "deletes-send"(ctx, room, body) {
    if (body.count !== room.held.length) {
      const error = "The files changed. Look again.";
      return { status: 409, body: { error, code: "changed_meanwhile" } };
    }
    // `deletes-partial`: the yes ran out partway, so some still wait (Amendment 50).
    const sent = ctx.state.scenario === "deletes-partial" ? Math.ceil(body.count / 2) : body.count;
    const gone = new Set(room.held.slice(0, sent));
    room.files = room.files.filter((f) => !gone.has(f.path));
    room.held = room.held.slice(sent);
    ctx.changed(room.id, ["files"]);
    return { sent, held: room.held.length };
  },
  "deletes-restore"(ctx, room) {
    // Only asked for: they wait until a member who has them sends them.
    const asked = new Set(room.held);
    const waiting = { state: "waiting", syncedAt: null, note: "nobody online has it yet" };
    room.files = room.files.map((f) => (asked.has(f.path) ? { ...f, ...waiting } : f));
    room.held = [];
    ctx.changed(room.id, ["files"]);
    return { restored: asked.size };
  },
  "file-open"(ctx, room, body) {
    // The daemon won't open a name with no extension, whatever its row says.
    if (/\.[^./ ]+$/.test(body.path)) return {};
    return { status: 409, body: { error: "script: opens only in its folder", code: "refused" } };
  },
  "file-show": () => ({}),
  "repo-link"(ctx, room, body) {
    const repo = {
      id: ctx.state.newId().slice(0, 16),
      name: String(body.path).split(/[\\/]/).pop(),
      path: body.path,
      remote: "",
      alsoLinkedBy: null,
      shared: true,
      rules: { branches: null, folders: null, exclude: [], builtinExclude: [".env"] },
    };
    room.repos.push(repo);
    ctx.changed(room.id, ["code"]);
    return { repo };
  },
  "repo-unlink"(ctx, room, body) {
    room.repos = room.repos.filter((r) => r.id !== body.repo);
    ctx.changed(room.id, ["code"]);
    return {};
  },
  "repo-rules"(ctx, room, body) {
    const repo = room.repos.find((r) => r.id === body.repo);
    if (!repo) return { status: 409, body: { error: "No such repo.", code: "refused" } };
    const { branches, folders, exclude, shared } = body;
    // A stop sends no rules; they stay for the next share.
    if (shared !== false) Object.assign(repo.rules, { branches, folders, exclude });
    repo.shared = shared !== false;
    ctx.changed(room.id, ["code"]);
    return { repo };
  },
  "share-review"(ctx, room, body) {
    const share = room.shares.find((s) => s.id === body.share);
    if (!share) return { status: 409, body: { error: "That share is gone.", code: "refused" } };
    const digest = sha256(shareBytes(share));
    ctx.shown.set(`${room.id} ${share.id}`, digest);
    // Flat beside `ok` (contract 4.5).
    return { ...share, sha256: digest, text: shownText(share) };
  },
  "share-answer"(ctx, room, body) {
    dropShare(ctx, room, body.share);
    return {};
  },
  "share-refuse-all"(ctx, room) {
    const refused = room.shares.length;
    for (const share of room.shares) dropShare(ctx, room, share.id);
    return { refused, failed: 0 };
  },
  "share-setting"(ctx, room, body) {
    room.settings.fileSharing = body.sharing;
    ctx.changed(room.id, ["settings"]);
    return { sharing: body.sharing };
  },
};
