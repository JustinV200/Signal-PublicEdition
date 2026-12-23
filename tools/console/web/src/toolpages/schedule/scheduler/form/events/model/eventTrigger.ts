// An event draft as the scheduler's trigger JSON (the shapes in `sched/triggers/signal` and
// `triggers/world/kinds`). Nothing is checked here: a box the scheduler would call a number but
// that isn't one stays text, so the scheduler words the refusal. Pure.
import { decimalOrText, numberOrText, present } from "../../model/values";
import type { EventDraft } from "./eventDraft";
import { kindOf } from "./kinds";

/** The `github` ref: digits are a PR number, other text a branch, blank neither. */
function githubRef(ref: string): Record<string, unknown> {
  const text = ref.trim();
  if (text === "") return {};
  return /^\d+$/.test(text) ? { pr: Number(text) } : { branch: text };
}

/** The outside-Signal kinds (without `kind` and `every_minutes`). */
function outsideFields(draft: EventDraft): Record<string, unknown> {
  switch (draft.eventKind) {
    case "mail":
      return { account: draft.mailAccount, query: draft.mailQuery };
    case "text":
      return {
        ...present("contact", draft.textFrom.trim()),
        ...present("words", draft.textWords.trim()),
      };
    case "room_message":
      return {
        ...present("room", draft.room),
        ...present("sender", draft.sender),
        ...(draft.mentionOnly ? { mention_only: true } : {}),
        // Sent as typed: trimming a saved " ai " would match more messages than before.
        ...(draft.roomWords.trim() === "" ? {} : { contains: draft.roomWords }),
      };
    case "calendar":
      return {
        minutes_before: numberOrText(draft.calMinutes) ?? "",
        ...present("title_has", draft.calTitle.trim()),
      };
    case "github":
      return { repo: draft.ghRepo, ...githubRef(draft.ghRef) };
    case "file":
      return { path: draft.filePath };
    case "web":
      return { url: draft.webUrl };
    default:
      return {
        command: draft.thCommand,
        field: draft.thField,
        [draft.thSide]: decimalOrText(draft.thValue) ?? "",
      };
  }
}

/** The inside-Signal kinds. */
function insideFields(draft: EventDraft): Record<string, unknown> {
  switch (draft.eventKind) {
    case "agent_finished":
    case "agent_approval":
      return { agent: draft.agent };
    case "usage_near_limit":
      return { window: draft.usageWindow, ...present("at_pct", numberOrText(draft.usagePct)) };
    case "tool_down":
      return { tool: draft.downTool };
    default:
      return { item: draft.chainItem, when: draft.chainWhen };
  }
}

/** The trigger JSON for the draft's event kind; polled kinds carry `every_minutes` when filled. */
export function eventTriggerOf(draft: EventDraft): Record<string, unknown> {
  const info = kindOf(draft.eventKind);
  const isOutside = info.group === "Outside Signal";
  return {
    kind: draft.eventKind,
    ...(isOutside ? outsideFields(draft) : insideFields(draft)),
    ...(info.isPolled ? present("every_minutes", numberOrText(draft.everyMinutes)) : {}),
  };
}
