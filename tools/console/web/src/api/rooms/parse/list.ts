// The list, settings, people, tools and Advanced replies.
import { numberOrNull } from "../../parseFields";
import type { Dict } from "../../parseFields";
import type {
  DmRequest,
  DmRow,
  InviteRow,
  JoiningRow,
  KnownPerson,
  RoomRow,
  RoomTools,
  RoomsAdvanced,
  RoomsListing,
  RoomsSettings,
  Standing,
  Unread,
} from "../types";
import { maybePerson, mode, modeOrNull, person, role } from "./common";
import {
  count,
  countOrNull,
  dict,
  flag,
  flagOrNull,
  maybe,
  oneOf,
  required,
  rows,
  strings,
  text,
  textOrNull,
  unchecked,
} from "./fields";
import { joinStage } from "./join";

const RELAY_MODES = ["public", "public_then_custom", "custom"] as const;
const LISTING_CHECKS = [
  "rooms",
  "dms",
  "dmRequests",
  "invites",
  "joining",
  "toVote",
  "unread",
] as const;
const DM_STATES = ["waiting", "open", "ended"] as const;
const ROW_CHECKS = [
  "mode",
  "role",
  "online",
  "members",
  "unread",
  "toVote",
  "sharesWaiting",
  "fullAuto",
  "standing",
  "lastActivity",
] as const;

export function unread(row: Dict): Unread {
  return {
    chat: count(row.chat),
    agent: count(row.agent),
    mentions: count(row.mentions),
    events: count(row.events),
  };
}

/** A missing or unrecognised state reads as `unknown`: never as a normal, live room. */
export function standing(value: unknown): Standing {
  const row = dict(value);
  if (row.state === "normal" || row.state === "left") return { state: row.state };
  if (row.state === "removed" || row.state === "ended")
    return { state: row.state, at: textOrNull(row.at) };
  if (row.state === "below_mode") return { state: "below_mode", yourMode: mode(row.yourMode) };
  if (row.state === "no_link") return { state: "no_link", lastSynced: textOrNull(row.lastSynced) };
  return { state: "unknown" };
}

function roomRow(row: Dict): RoomRow | null {
  const id = text(row.id);
  if (!id) return null;
  const missed = unchecked(row.unchecked, ROW_CHECKS);
  // A field named there claims nothing, so what would read as news is blanked.
  const sent = (name: (typeof ROW_CHECKS)[number]) => (missed.includes(name) ? null : row[name]);
  return {
    id,
    name: text(row.name),
    mode: modeOrNull(row.mode),
    role: role(row.role),
    online: numberOrNull(row.online),
    members: numberOrNull(row.members),
    unread: maybe(row.unread, unread),
    toVote: countOrNull(sent("toVote")),
    sharesWaiting: countOrNull(sent("sharesWaiting")),
    fullAuto: flagOrNull(sent("fullAuto")),
    standing: standing(sent("standing")),
    lastActivity: textOrNull(row.lastActivity),
    unchecked: missed,
  };
}

export function dmRow(row: Dict): DmRow | null {
  const id = text(row.id);
  const who = maybePerson(row.person);
  if (!id || !who) return null;
  const current = text(row.current);
  return {
    id,
    person: who,
    state: oneOf(row.state, DM_STATES, "unknown"),
    online: flagOrNull(row.online),
    lastSeen: textOrNull(row.lastSeen),
    unread: maybe(row.unread, unread),
    folder: flag(row.folder),
    you: flag(row.you),
    them: flag(row.them),
    filesFolder: textOrNull(row.filesFolder),
    blocked: flag(row.blocked),
    older: strings(row.older),
    ...(current && { current }),
  };
}

function dmRequest(row: Dict): DmRequest | null {
  const who = maybePerson(row.person);
  const room = dict(row.room);
  if (!who || !text(room.id)) return null;
  return { person: who, room: { id: text(room.id), name: text(room.name) }, at: text(row.at) };
}

function inviteRow(row: Dict): InviteRow | null {
  const invite = text(row.invite);
  const room = text(row.room);
  const inviter = maybePerson(row.inviter);
  if (!invite || !room || !inviter) return null;
  return {
    invite,
    room,
    roomName: text(row.roomName),
    mode: modeOrNull(row.mode),
    inviter,
    expiresAt: text(row.expiresAt),
  };
}

function joiningRow(row: Dict): JoiningRow | null {
  const room = text(row.room);
  if (!room) return null;
  const missed = unchecked(row.unchecked, ["stage", "votesLeft"]);
  const isUnread = missed.includes("stage") || typeof row.stage !== "string";
  return {
    room,
    name: text(row.name),
    stage: isUnread ? null : joinStage(row.stage),
    votesLeft: missed.includes("votesLeft") ? null : numberOrNull(row.votesLeft),
    unchecked: missed,
  };
}

/** GET /api/rooms. @throws Error when the reply isn't an object. */
export function parseListing(raw: unknown): RoomsListing {
  return required(raw, (body) => {
    const missed = unchecked(body.unchecked, LISTING_CHECKS);
    // A named sum is only a floor: a 0 then says nothing.
    const toVote = countOrNull(body.toVote);
    return {
      rooms: rows(body.rooms, roomRow),
      dms: rows(body.dms, dmRow),
      dmRequests: rows(body.dmRequests, dmRequest),
      dmsBuilt: flag(body.dmsBuilt),
      invites: rows(body.invites, inviteRow),
      joining: rows(body.joining, joiningRow),
      lastRoom: textOrNull(body.lastRoom),
      toVote: missed.includes("toVote") && toVote === 0 ? null : toVote,
      unread: count(body.unread),
      unchecked: missed,
    };
  });
}

/** GET /api/rooms/settings. @throws Error when the reply isn't an object. */
export function parseRoomsSettings(raw: unknown): RoomsSettings {
  return required(raw, (body) => {
    const relays = dict(body.relays);
    return {
      relays: { mode: oneOf(relays.mode, RELAY_MODES, "custom"), urls: strings(relays.urls) },
      sendTyping: flag(body.sendTyping),
      sendReceipts: flag(body.sendReceipts),
      email: maybe(body.email, (email) =>
        text(email.address)
          ? { address: text(email.address), consentedAt: text(email.consentedAt) }
          : null,
      ),
    };
  });
}

function knownPerson(row: Dict): KnownPerson | null {
  const who = person(row);
  if (!who) return null;
  return {
    ...who,
    online: flagOrNull(row.online),
    lastSeen: textOrNull(row.lastSeen),
    rooms: rows(row.rooms, (room) =>
      text(room.id) ? { id: text(room.id), name: text(room.name) } : null,
    ),
  };
}

/** GET /api/rooms/people. */
export const parsePeople = (raw: unknown): KnownPerson[] => rows(dict(raw).people, knownPerson);

/** GET /api/rooms/tools. */
export function parseRoomTools(raw: unknown): RoomTools {
  const body = dict(raw);
  return { builtin: strings(body.builtin), servers: strings(body.servers) };
}

/** The provider's `advanced`. @throws Error when it isn't an object. */
export function parseRoomsAdvanced(raw: unknown): RoomsAdvanced {
  return required(raw, (body) => ({
    keyFull: text(body.keyFull),
    nodeId: text(body.nodeId),
    roomsFolder: textOrNull(body.roomsFolder),
    links: rows(body.links, (link) => ({
      name: text(link.name),
      path: oneOf(link.path, ["direct", "relay"], null),
      relay: textOrNull(link.relay),
      rttMs: numberOrNull(link.rttMs),
    })),
    unchecked: unchecked(body.unchecked, ["links", "roomsFolder"]),
  }));
}
