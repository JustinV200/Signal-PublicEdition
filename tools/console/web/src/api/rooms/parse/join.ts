// Join state, the pre-join summary, join requests, codes and suggestions.
import type { Dict } from "../../parseFields";
import type {
  JoinCode,
  JoinRequest,
  JoinStage,
  JoinState,
  RoomSummary,
  Suggestion,
  SummaryRead,
} from "../types";
import { maybePerson, mode, people, ROOM_MODES } from "./common";
import {
  count,
  countOrNull,
  dict,
  flag,
  flagOrNull,
  maybe,
  oneOf,
  required,
  strings,
  stringsOrNull,
  text,
  textOrNull,
} from "./fields";
import { numberOrNull } from "../../parseFields";

const STAGES = [
  "summary",
  "requested",
  "syncing",
  "denied",
  "refused",
  "confirm_again",
  "joined",
  "left",
  "withdrawn",
  "removed",
  "ended",
  "unknown",
] as const;
const RUNS_ON = ["asker", "owner", "member"] as const;
const ALLOWS = [
  "sharedFolder",
  "roomSkills",
  "roomAgent",
  "requestsToYourMain",
  "codeWipSharing",
  "intents",
] as const;

/** A missing or unrecognised stage reads as `unknown`: nothing to confirm, not joined. */
export const joinStage = (value: unknown): JoinStage => oneOf(value, STAGES, "unknown");

export function joinState(row: Dict): JoinState | null {
  const room = text(row.room);
  if (!room) return null;
  return {
    room,
    name: text(row.name),
    stage: joinStage(row.stage),
    ready: flag(row.ready),
    votes: maybe(row.votes, (votes) => ({
      approved: people(votes.approved),
      waitingOn: people(votes.waitingOn),
    })),
    newMembers: people(row.newMembers),
    deniedBy: maybePerson(row.deniedBy),
    text: text(row.text),
  };
}

/** GET …/join. @throws Error on a reply without a room. */
export const parseJoinState = (raw: unknown): JoinState => required(raw, joinState);

// An empty hash is a real reply that can't be used. A missing room or hash, an unknown mode or
// an unreadable flag rejects the reply.
function summary(row: Dict): RoomSummary | null {
  const room = text(row.room);
  const hash = text(row.hash);
  const allows = dict(row.allows);
  // This screen warns about what joining allows, so it has no fallback: an unknown mode or an
  // unreadable flag must not show as the least risk.
  const isReadable =
    ROOM_MODES.some((known) => known === row.mode) &&
    ALLOWS.every((name) => typeof allows[name] === "boolean");
  if (!room || typeof row.hash !== "string" || !isReadable) return null;
  const payer = dict(row.payer);
  const report = dict(row.joinReport);
  return {
    room,
    hash,
    name: text(row.name),
    members: people(row.members),
    mode: mode(row.mode),
    modeLine: text(row.modeLine),
    allows: {
      sharedFolder: flag(allows.sharedFolder),
      roomSkills: flag(allows.roomSkills),
      roomAgent: flag(allows.roomAgent),
      requestsToYourMain: flag(allows.requestsToYourMain),
      codeWipSharing: flag(allows.codeWipSharing),
      intents: flag(allows.intents),
    },
    model: textOrNull(row.model),
    payer: {
      runsOn: oneOf(payer.runsOn, RUNS_ON, "asker"),
      member: maybePerson(payer.member),
      text: text(payer.text),
    },
    joinReport: { automatic: strings(report.automatic), optIn: strings(report.optIn) },
    ipNotice: text(row.ipNotice),
    fullTrustWarning: stringsOrNull(row.fullTrustWarning),
  };
}

/** GET …/summary. @throws Error on a ready reply whose summary can't be read in full. */
export function parseSummaryRead(raw: unknown): SummaryRead {
  const body = dict(raw);
  if (body.ready !== true) return { ready: false, text: text(body.text) };
  const read = maybe(body.summary, summary);
  if (!read) throw new Error("couldn't read the room's summary");
  return { ready: true, summary: read };
}

export function joinRequest(row: Dict): JoinRequest | null {
  const id = text(row.id);
  const joiner = maybePerson(row.joiner);
  if (!id || !joiner) return null;
  return {
    id,
    joiner,
    via: oneOf(row.via, ["code", "invite"], "code"),
    at: textOrNull(row.at),
    codePublic: textOrNull(row.codePublic),
    inviter: maybePerson(row.inviter),
    approved: people(row.approved),
    waitingOn: people(row.waitingOn),
    youCanVote: flag(row.youCanVote),
    youCanOverride: flag(row.youCanOverride),
  };
}

export function joinCode(row: Dict): JoinCode | null {
  const id = text(row.id);
  const author = maybePerson(row.author);
  if (!id || !author) return null;
  return {
    id,
    author,
    publicPart: textOrNull(row.publicPart),
    expiresAt: text(row.expiresAt),
    secondsLeft: count(row.secondsLeft),
    uses: numberOrNull(row.uses),
    openHere: flagOrNull(row.openHere),
    failed: countOrNull(row.failed),
  };
}

export function suggestion(row: Dict): Suggestion | null {
  const id = text(row.id);
  const by = maybePerson(row.by);
  const invitee = maybePerson(row.invitee);
  return id && by && invitee ? { id, by, invitee, at: text(row.at) } : null;
}
