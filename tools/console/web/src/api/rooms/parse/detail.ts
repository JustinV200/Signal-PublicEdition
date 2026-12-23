// GET /api/rooms/{room} (the head and the asked parts) and the action preview.
import { numberOrNull } from "../../parseFields";
import type { Dict } from "../../parseFields";
import { parsePart } from "../../toolpages";
import type {
  ActionPreview,
  Grant,
  HistoryRow,
  Member,
  MembersPart,
  Power,
  RoomCan,
  RoomDetail,
  RoomHead,
  RoomPartName,
  RotatePlan,
} from "../types";
import { maybePerson, mode, people, person, role, ROOM_MODES } from "./common";
import { codePart, waitingShare } from "./code";
import {
  count,
  countOrNull,
  dict,
  flag,
  flagOrNull,
  known,
  maybe,
  oneOf,
  required,
  rows,
  rowsOrNull,
  strings,
  text,
  textOrNull,
  unchecked,
} from "./fields";
import { joinCode, joinRequest, suggestion } from "./join";
import { dmRow, standing } from "./list";
import { agentPart, filesPart, reportsPart, settingsPart, skillsPart } from "./settings";

const GRANTS: readonly Grant[] = ["invite", "approve_joins", "settings", "shared_files"];
const POWERS: readonly Power[] = ["invite", "shared_files", "clear"];
const HEAD_CHECKS = [
  "online",
  "lastSynced",
  "syncing",
  "fullAuto",
  "standing",
  "requests",
  "suggestions",
  "sharesWaiting",
  "folder",
] as const;

function canAct(row: Dict): RoomCan {
  return {
    invite: flag(row.invite),
    kickMembers: flag(row.kickMembers),
    kickManagers: flag(row.kickManagers),
    promoteDemote: flag(row.promoteDemote),
    grants: flag(row.grants),
    powers: flag(row.powers),
    settings: flag(row.settings),
    mode: flag(row.mode),
    end: flag(row.end),
    transfer: flag(row.transfer),
    clear: flag(row.clear),
  };
}

function head(row: Dict): RoomHead | null {
  const id = text(row.id);
  if (!id) return null;
  const you = dict(row.you);
  const kind = oneOf(row.kind, ["room", "dm"], "room");
  const dm = maybe(row.dm, dmRow);
  // A direct message without its row can't be drawn as anything true.
  if (kind === "dm" && !dm) return null;
  const missed = unchecked(row.unchecked, HEAD_CHECKS);
  // A field named there claims nothing, so what would read as news is blanked.
  const sent = (name: (typeof HEAD_CHECKS)[number]) => (missed.includes(name) ? null : row[name]);
  return {
    id,
    name: text(row.name),
    kind,
    dm,
    mode: mode(row.mode),
    yourMode: mode(row.yourMode),
    you: { key: text(you.key), role: role(you.role), canAct: canAct(dict(you.canAct)) },
    online: numberOrNull(row.online),
    memberCount: count(row.memberCount),
    lastSynced: textOrNull(row.lastSynced),
    syncing: flag(row.syncing),
    fullAuto: flagOrNull(sent("fullAuto")),
    standing: standing(sent("standing")),
    requests: rowsOrNull(sent("requests"), joinRequest),
    suggestions: rows(row.suggestions, suggestion),
    optInNeeded: flag(row.optInNeeded),
    recoveryCodeWaiting: flag(row.recoveryCodeWaiting),
    sharesWaiting: countOrNull(sent("sharesWaiting")),
    folder: textOrNull(row.folder),
    unchecked: missed,
  };
}

function member(row: Dict): Member | null {
  const who = person(row);
  if (!who) return null;
  return {
    ...who,
    you: flag(row.you),
    online: flagOrNull(row.online),
    lastSeen: textOrNull(row.lastSeen),
    grants: known(row.grants, GRANTS),
    powers: known(row.powers, POWERS),
    mode: oneOf(row.mode, ROOM_MODES, null),
    optedIn: flag(row.optedIn),
    optInText: textOrNull(row.optInText),
  };
}

function membersPart(raw: unknown): MembersPart {
  return required(raw, (body) => {
    const missed = unchecked(body.unchecked, ["online", "pending"]);
    return {
      members: rows(body.members, member),
      pending: missed.includes("pending") ? null : rowsOrNull(body.pending, joinRequest),
      kicked: people(body.kicked),
      unchecked: missed,
    };
  });
}

function historyRow(row: Dict): HistoryRow | null {
  const id = text(row.id);
  const by = maybePerson(row.by);
  if (!id || !by) return null;
  return {
    id,
    at: text(row.at),
    by,
    op: text(row.op),
    words: text(row.words),
    dropped: textOrNull(row.dropped),
  };
}

const PARTS: { [P in Exclude<RoomPartName, "head">]: (data: unknown) => unknown } = {
  members: membersPart,
  codes: (raw) => required(raw, (body) => ({ codes: rows(body.codes, joinCode) })),
  history: (raw) =>
    required(raw, (body) => ({
      rows: rows(body.rows, historyRow),
      leftOut: countOrNull(body.leftOut),
    })),
  files: filesPart,
  agent: agentPart,
  skills: skillsPart,
  settings: settingsPart,
  reports: reportsPart,
  code: codePart,
  shares: (raw) => required(raw, (body) => ({ shares: rows(body.shares, waitingShare) })),
};

/**
 * The detail reply: `head`, plus each asked part (a missing or malformed one is a failed
 * part). @throws Error when the head can't be read.
 */
export function parseRoomDetail(raw: unknown, asked: readonly RoomPartName[]): RoomDetail {
  const body = dict(raw);
  const detail: Record<string, unknown> = { head: required(body.head, head) };
  for (const name of asked) {
    if (name !== "head") detail[name] = parsePart(body[name], PARTS[name]);
  }
  return detail as unknown as RoomDetail;
}

/** An `allowed` that is neither true nor null reads as false. */
export function parsePreview(raw: unknown): ActionPreview {
  return required(raw, (body) => ({
    op: text(body.op),
    allowed: body.allowed === null ? null : flag(body.allowed),
    reason: textOrNull(body.reason),
    needsDialog: body.needsDialog !== false,
    title: text(body.title),
    fingerprint: textOrNull(body.fingerprint),
    lines: strings(body.lines),
    voids: rows(body.voids, historyRow),
  }));
}

export function rotatePlan(row: Dict): RotatePlan {
  return {
    parent: text(row.parent),
    voids: rows(row.voids, historyRow),
    rejected: count(row.rejected),
    mustPick: flag(row.mustPick),
    branches: rows(row.branches, (branch) =>
      text(branch.tip) ? { tip: text(branch.tip), rows: rows(branch.rows, historyRow) } : null,
    ),
    checkedWith: strings(row.checkedWith),
    notChecked: strings(row.notChecked),
  };
}
