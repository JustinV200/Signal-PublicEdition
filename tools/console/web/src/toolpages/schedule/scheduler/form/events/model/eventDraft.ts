// The event trigger's boxes as the form holds them (all text, as the rest of the draft), a
// blank set, and `eventDraftOf` to read a saved event trigger back. Pure; `eventTrigger.ts`
// goes the other way.
import { isEventKind } from "./kinds";
import type { EventKind } from "./kinds";

export interface EventDraft {
  eventKind: EventKind;
  everyMinutes: string;
  mailAccount: string;
  mailQuery: string;
  textFrom: string;
  textWords: string;
  /** A room id, or "" for any room. */
  room: string;
  /** A member's identity key, or "" for anyone. */
  sender: string;
  mentionOnly: boolean;
  /** The text a room message must contain, kept as typed. */
  roomWords: string;
  calMinutes: string;
  calTitle: string;
  ghRepo: string;
  ghRef: string;
  filePath: string;
  webUrl: string;
  thCommand: string;
  thField: string;
  thSide: "above" | "below";
  thValue: string;
  agent: string;
  usageWindow: "five_hour" | "weekly" | "either";
  usagePct: string;
  downTool: string;
  chainItem: string;
  chainWhen: "finishes" | "fails" | "either";
}

/** The scheduler's default check beat, in minutes. */
export const DEFAULT_EVERY_MINUTES = 10;

/** Blank boxes: a mail event, 15 minutes before a calendar event, the 5-hour usage window. */
export function newEventDraft(): EventDraft {
  return {
    eventKind: "mail",
    everyMinutes: String(DEFAULT_EVERY_MINUTES),
    mailAccount: "",
    mailQuery: "",
    textFrom: "",
    textWords: "",
    room: "",
    sender: "",
    mentionOnly: false,
    roomWords: "",
    calMinutes: "15",
    calTitle: "",
    ghRepo: "",
    ghRef: "",
    filePath: "",
    webUrl: "",
    thCommand: "",
    thField: "",
    thSide: "above",
    thValue: "",
    agent: "any_manager",
    usageWindow: "five_hour",
    usagePct: "",
    downTool: "any",
    chainItem: "",
    chainWhen: "finishes",
  };
}

/** A stored value as the text a box shows ("" for anything that isn't text or a number). */
const textOf = (value: unknown): string =>
  typeof value === "string" || typeof value === "number" ? String(value) : "";

/** A stored choice when it is one of `allowed`, else `fallback`. */
function choiceOf<T extends string>(value: unknown, allowed: readonly T[], fallback: T): T {
  return allowed.find((choice) => choice === value) ?? fallback;
}

const isFilledText = (value: unknown) => typeof value === "string" && value.trim() !== "";

/** Whether every filter a room trigger holds can be shown. One that can't would open as an empty box, and Save would widen it to "any". */
function isReadableRoomTrigger(trigger: Record<string, unknown>): boolean {
  return (
    ["room", "sender", "contains"].every(
      (key) => !(key in trigger) || isFilledText(trigger[key]),
    ) &&
    (!("mention_only" in trigger) || typeof trigger.mention_only === "boolean")
  );
}

/** The boxes for the kind's own keys (everything but `everyMinutes`). */
function kindFields(trigger: Record<string, unknown>): Partial<EventDraft> {
  const hasBelow = "below" in trigger;
  switch (trigger.kind) {
    case "mail":
      return { mailAccount: textOf(trigger.account), mailQuery: textOf(trigger.query) };
    case "text":
      return { textFrom: textOf(trigger.contact), textWords: textOf(trigger.words) };
    case "room_message":
      return {
        room: textOf(trigger.room),
        sender: textOf(trigger.sender),
        mentionOnly: trigger.mention_only === true,
        roomWords: textOf(trigger.contains),
      };
    case "calendar":
      return { calMinutes: textOf(trigger.minutes_before), calTitle: textOf(trigger.title_has) };
    case "github":
      return { ghRepo: textOf(trigger.repo), ghRef: textOf(trigger.pr ?? trigger.branch) };
    case "file":
      return { filePath: textOf(trigger.path) };
    case "web":
      return { webUrl: textOf(trigger.url) };
    case "threshold":
      return {
        thCommand: textOf(trigger.command),
        thField: textOf(trigger.field),
        thSide: hasBelow ? "below" : "above",
        thValue: textOf(hasBelow ? trigger.below : trigger.above),
      };
    case "agent_finished":
    case "agent_approval":
      return { agent: textOf(trigger.agent) };
    case "usage_near_limit":
      return {
        usageWindow: choiceOf(
          trigger.window,
          ["five_hour", "weekly", "either"] as const,
          "five_hour",
        ),
        usagePct: textOf(trigger.at_pct),
      };
    case "tool_down":
      return { downTool: textOf(trigger.tool) };
    default:
      return {
        chainItem: textOf(trigger.item),
        chainWhen: choiceOf(trigger.when, ["finishes", "fails", "either"] as const, "finishes"),
      };
  }
}

/** The draft boxes for a saved event trigger, or null when its kind isn't one the form builds or a room filter can't be shown. */
export function eventDraftOf(trigger: Record<string, unknown>): Partial<EventDraft> | null {
  if (!isEventKind(trigger.kind)) return null;
  if (trigger.kind === "room_message" && !isReadableRoomTrigger(trigger)) return null;
  return {
    eventKind: trigger.kind,
    everyMinutes: textOf(trigger.every_minutes) || String(DEFAULT_EVERY_MINUTES),
    ...kindFields(trigger),
  };
}
