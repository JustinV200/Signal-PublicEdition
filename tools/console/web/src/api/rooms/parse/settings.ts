// The agent, files, skills, settings and reports parts.
import { numberOrNull } from "../../parseFields";
import type { Dict } from "../../parseFields";
import type {
  AgentPart,
  FilesPart,
  MemberRelay,
  MemberReport,
  Payer,
  RelayLimits,
  ReportOptIn,
  ReportTick,
  RoomAccess,
  RoomFile,
  RoomSkill,
  RoomSkillReview,
  RoomSkillsPart,
  SettingsPart,
} from "../types";
import { maybePerson, mode, namedKey } from "./common";
import {
  count,
  dict,
  flag,
  flagOrNull,
  known,
  maybe,
  oneOf,
  required,
  rows,
  strings,
  text,
  textOrNull,
  unchecked,
} from "./fields";
import { workingAsk } from "./thread";

const REPORT_TICKS: readonly ReportTick[] = ["files", "information", "scripts"];
const FILE_STATES = ["synced", "syncing", "waiting"] as const;
const SKILL_STATES = ["approved", "auto_approved", "changed", "not_approved"] as const;

export function access(row: Dict): RoomAccess {
  return {
    toolPicks: strings(row.toolPicks),
    fullAuto: flag(row.fullAuto),
    contribute: flagOrNull(row.contribute),
    contributing: flagOrNull(row.contributing),
  };
}

export function payer(row: Dict): Payer {
  return {
    runsOn: oneOf(row.runsOn, ["asker", "owner", "member"], "asker"),
    member: textOrNull(row.member),
    include: strings(row.include),
    exclude: strings(row.exclude),
  };
}

export function agentPart(raw: unknown): AgentPart {
  return required(raw, (body) => ({
    enabled: flag(body.enabled),
    model: textOrNull(body.model),
    payer: maybe(body.payer, payer),
    asks: rows(body.asks, workingAsk),
    threadPct: numberOrNull(body.threadPct),
    lastCompact: textOrNull(body.lastCompact),
    lastClear: textOrNull(body.lastClear),
    lastError: textOrNull(body.lastError),
    access: access(dict(body.access)),
  }));
}

export function roomFile(row: Dict): RoomFile | null {
  const path = text(row.path);
  if (!path) return null;
  return {
    path,
    size: count(row.size),
    author: maybe(row.author, namedKey) ?? { key: "", name: "", keyShort: "", keyFull: "" },
    agent: textOrNull(row.agent),
    version: text(row.version),
    state: oneOf(row.state, FILE_STATES, "waiting"),
    done: numberOrNull(row.done),
    syncedAt: textOrNull(row.syncedAt),
    // Only a real `false` allows Open.
    executable: row.executable !== false,
    conflict: flag(row.conflict),
    note: textOrNull(row.note),
  };
}

export function filesPart(raw: unknown): FilesPart {
  return required(raw, (body) => ({
    rows: rows(body.rows, roomFile),
    lastSynced: textOrNull(body.lastSynced),
    folder: textOrNull(body.folder),
    heldDeletes: maybe(body.heldDeletes, (held) =>
      count(held.count) > 0 ? { count: count(held.count), sample: strings(held.sample) } : null,
    ),
    unchecked: unchecked(body.unchecked, ["rows", "folder", "heldDeletes"]),
  }));
}

function skill(row: Dict): RoomSkill | null {
  const name = text(row.name);
  const digest = text(row.digest);
  if (!name || !digest) return null;
  return {
    name,
    digest,
    description: text(row.description),
    fileCount: count(row.fileCount),
    totalBytes: count(row.totalBytes),
    state: oneOf(row.state, SKILL_STATES, "not_approved"),
    problem: textOrNull(row.problem),
  };
}

export function skillsPart(raw: unknown): RoomSkillsPart {
  return required(raw, (body) => ({
    available: flag(body.available),
    reason: textOrNull(body.reason),
    autoApprove: flag(body.autoApprove),
    skills: rows(body.skills, skill),
    unchecked: unchecked(body.unchecked, ["skills"]),
  }));
}

export function memberRelay(row: Dict): MemberRelay {
  return {
    on: flag(row.on),
    running: flag(row.running),
    url: textOrNull(row.url),
    clients: count(row.clients),
    reached: flag(row.reached),
    error: textOrNull(row.error),
    usage: maybe(row.usage, (usage) => ({
      usedBytes: count(usage.usedBytes),
      monthlyBytes: count(usage.monthlyBytes),
      spent: flag(usage.spent),
    })),
  };
}

export function relayLimits(row: Dict): RelayLimits {
  return {
    bytesPerSec: count(row.bytesPerSec),
    monthlyBytes: count(row.monthlyBytes),
    newConnsPerMin: count(row.newConnsPerMin),
  };
}

export function reportOptIn(row: Dict): ReportOptIn {
  return {
    ticked: known(row.ticked, REPORT_TICKS),
    files: rows(row.files, (file) =>
      text(file.name) ? { name: text(file.name), size: count(file.size) } : null,
    ),
    information: textOrNull(row.information),
    scripts: rows(row.scripts, (script) =>
      text(script.name) ? { name: text(script.name), about: textOrNull(script.about) } : null,
    ),
    tooBig: flag(row.tooBig),
    collecting: flag(row.collecting),
  };
}

export function settingsPart(raw: unknown): SettingsPart {
  return required(raw, (body) => ({
    mode: mode(body.mode),
    name: text(body.name),
    model: textOrNull(body.model),
    payer: maybe(body.payer, payer),
    access: maybe(body.access, access),
    optIn: maybe(body.optIn, reportOptIn),
    email: textOrNull(body.email),
    relay: maybe(body.relay, memberRelay),
    relayLimits: relayLimits(dict(body.relayLimits)),
    fileSharing: oneOf(body.fileSharing, ["on", "ask", "off"], null),
    unchecked: unchecked(body.unchecked, ["payer", "access", "optIn", "relay", "fileSharing"]),
  }));
}

// Only a real `binary: false` shows text.
function reviewFile(row: Dict): RoomSkillReview["files"][number] {
  const binary = row.binary !== false;
  return {
    path: text(row.path),
    size: count(row.size),
    sha256: text(row.sha256),
    binary,
    text: binary ? null : textOrNull(row.text),
    note: textOrNull(row.note),
  };
}

/**
 * GET …/skill. Unlike an import's review (api/skills `parseReview`), an incomplete one is
 * read, not refused, and no row is dropped. @throws Error without a list of files.
 */
export function parseRoomSkillReview(raw: unknown): RoomSkillReview {
  return required(raw, (body) => {
    if (!Array.isArray(body.files)) return null;
    return {
      name: text(body.name),
      source: text(body.source),
      digest: text(body.digest),
      fileCount: count(body.fileCount),
      totalBytes: count(body.totalBytes),
      files: body.files.map((file) => reviewFile(dict(file))),
      diff: null,
      diffError: "",
    };
  });
}

function report(row: Dict): MemberReport | null {
  const person = maybePerson(row.person);
  if (!person) return null;
  const computer = dict(row.computer);
  const claude = dict(row.claude);
  return {
    person,
    at: text(row.at),
    tools: rows(row.tools, (tool) =>
      text(tool.id)
        ? { id: text(tool.id), name: text(tool.name), shared: flag(tool.shared) }
        : null,
    ),
    computer: {
      os: textOrNull(computer.os),
      cpu: textOrNull(computer.cpu),
      cores: numberOrNull(computer.cores),
      ramGb: numberOrNull(computer.ramGb),
      gpus: rows(computer.gpus, (gpu) => ({
        name: text(gpu.name),
        vramGb: numberOrNull(gpu.vramGb),
      })),
      diskGb: numberOrNull(computer.diskGb),
      diskFreeGb: numberOrNull(computer.diskFreeGb),
    },
    claude: {
      plan: textOrNull(claude.plan),
      fiveHourLeftPct: numberOrNull(claude.fiveHourLeftPct),
      weeklyLeftPct: numberOrNull(claude.weeklyLeftPct),
    },
    skills: strings(row.skills),
    mcpServers: strings(row.mcpServers),
  };
}

export function reportsPart(raw: unknown): { reports: MemberReport[]; unchecked: "reports"[] } {
  return required(raw, (body) => ({
    reports: rows(body.reports, report),
    unchecked: unchecked(body.unchecked, ["reports"]),
  }));
}
