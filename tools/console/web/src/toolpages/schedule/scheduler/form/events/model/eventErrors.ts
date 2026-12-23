// Which event or notify field a scheduler error key belongs to, and the keys that name another
// item rather than a typo. Pure; `model/errorFields.ts` spreads the field table into its own.
import type { EventDraft } from "./eventDraft";
import type { NotifyDraft } from "./notify";

export const EVENT_FIELD_OF: Readonly<Record<string, keyof EventDraft | keyof NotifyDraft>> = {
  "trigger.account": "mailAccount",
  "trigger.query": "mailQuery",
  "trigger.contact": "textFrom",
  "trigger.words": "textWords",
  "trigger.room": "room",
  "trigger.sender": "sender",
  "trigger.mention_only": "mentionOnly",
  "trigger.contains": "roomWords",
  "trigger.minutes_before": "calMinutes",
  "trigger.title_has": "calTitle",
  "trigger.repo": "ghRepo",
  "trigger.pr": "ghRef",
  "trigger.branch": "ghRef",
  "trigger.path": "filePath",
  "trigger.url": "webUrl",
  "trigger.command": "thCommand",
  "trigger.field": "thField",
  "trigger.above": "thValue",
  "trigger.below": "thValue",
  "trigger.agent": "agent",
  "trigger.window": "usageWindow",
  "trigger.at_pct": "usagePct",
  "trigger.tool": "downTool",
  "trigger.item": "chainItem",
  "trigger.when": "chainWhen",
  "trigger.every_minutes": "everyMinutes",
  "action.channels": "channels",
  "action.text": "notifyText",
  "action.hand_to_main": "handToMain",
};

/**
 * A refusal on one of these alone is about another schedule (a chain that would loop, an agent
 * trigger that would feed itself), so the status line carries its words as well as the field.
 */
export const CROSS_ITEM_KEYS: ReadonlySet<string> = new Set(["trigger.item", "trigger.agent"]);
