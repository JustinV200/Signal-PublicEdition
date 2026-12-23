// Parses the Texts provider's JSON (`view`, `advanced`) at the page's boundary. Every field
// is untrusted until it passes a check here; any odd field reads as empty. Conversation
// names, numbers and group members are other people's data: text only. No message body
// is ever part of this data.
import { dictList, isDict, numberOrNull, stringOr } from "../../../api";

/** The phone block's facts. */
export interface PhoneInfo {
  /** true paired, false not paired, null when the check couldn't run (`message` says why). */
  paired: boolean | null;
  /** `responding`, `unresponsive` or `unknown`. */
  phone: string;
  lastSync: string | null;
  isDaemonRunning: boolean;
  message: string;
  warnings: string[];
}

/** One conversation's row. */
export interface Conversation {
  name: string;
  isGroup: boolean;
  participants: string[];
  lastMessageTime: string | null;
  /** gmcli keeps unread as a flag per conversation, not a count. */
  isUnread: boolean;
}

/** The update texts sent to the owner. */
export interface NotifyCounts {
  sentThisHour: number;
  cap: number;
  queued: number;
}

/** The Texts page's view. */
export interface TextsData {
  readAt: string | null;
  phone: PhoneInfo;
  conversations: Conversation[];
  /** Why there is no list although the phone is paired; null when there is one. */
  conversationsError: string | null;
  notify: NotifyCounts;
  isTextingOthers: boolean;
}

/** The Texts page's `advanced` data. */
export interface TextsAdvancedData {
  /** `gmcli v1.2.0` from `rcs status`; null from an rcs that predates it. */
  engine: string | null;
  enginePath: string;
  storePath: string;
  /** null when the status didn't say. */
  isStoreOwnerOnly: boolean | null;
  bitlocker: string | null;
  isOwnerChannelSet: boolean;
  waitingOnMain: number;
  isTextingOthers: boolean;
  notify: NotifyCounts;
  daemonLog: string;
}

const NO_NOTIFY: NotifyCounts = { sentThisHour: 0, cap: 0, queued: 0 };

function parsePhone(raw: unknown): PhoneInfo {
  const phone = isDict(raw) ? raw : {};
  const warnings = Array.isArray(phone.warnings) ? phone.warnings : [];
  return {
    paired: typeof phone.paired === "boolean" ? phone.paired : null,
    phone: stringOr(phone.phone, ""),
    lastSync: stringOr(phone.last_sync, null),
    isDaemonRunning: phone.daemon_running === true,
    message: stringOr(phone.message, ""),
    warnings: warnings.filter((warning): warning is string => typeof warning === "string"),
  };
}

function parseNotify(raw: unknown): NotifyCounts {
  if (!isDict(raw)) return NO_NOTIFY;
  return {
    sentThisHour: numberOrNull(raw.sent_this_hour) ?? 0,
    cap: numberOrNull(raw.cap) ?? 0,
    queued: numberOrNull(raw.queued) ?? 0,
  };
}

/** The `view` JSON; not paired, no conversations when it isn't the expected object. */
export function parseTexts(raw: unknown): TextsData {
  const view = isDict(raw) ? raw : {};
  return {
    readAt: stringOr(view.read_at, null),
    phone: parsePhone(view.phone),
    conversations: dictList(view.conversations).map((row) => ({
      name: stringOr(row.name, ""),
      isGroup: row.is_group === true,
      participants: (Array.isArray(row.participants) ? row.participants : []).filter(
        (person): person is string => typeof person === "string",
      ),
      lastMessageTime: stringOr(row.last_message_time, null),
      isUnread: row.unread === true,
    })),
    conversationsError: stringOr(view.conversations_error, null),
    notify: parseNotify(view.notify),
    isTextingOthers: view.texting_others === true,
  };
}

/** The `advanced` JSON; null when there is none (not read yet, or not an object). */
export function parseTextsAdvanced(raw: unknown): TextsAdvancedData | null {
  if (!isDict(raw)) return null;
  return {
    engine: stringOr(raw.engine, null),
    enginePath: stringOr(raw.engine_path, ""),
    storePath: stringOr(raw.store_path, ""),
    isStoreOwnerOnly: typeof raw.store_owner_only === "boolean" ? raw.store_owner_only : null,
    bitlocker: stringOr(raw.bitlocker, null),
    isOwnerChannelSet: raw.owner_channel_set === true,
    waitingOnMain: numberOrNull(raw.waiting_on_main) ?? 0,
    isTextingOthers: raw.texting_others === true,
    notify: parseNotify(raw.notify),
    daemonLog: stringOr(raw.daemon_log, ""),
  };
}
