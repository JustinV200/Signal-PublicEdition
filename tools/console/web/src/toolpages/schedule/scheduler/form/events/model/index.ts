// Entry of the event and notify draft model (pure): kinds, draft boxes, trigger and action JSON,
// error keys and select choices. The UI entry (`../index.ts`) comes with the event form.
export { eventChoices, scheduleChoices } from "./choices";
export type { Choice } from "./choices";
export { DEFAULT_EVERY_MINUTES, eventDraftOf, newEventDraft } from "./eventDraft";
export type { EventDraft } from "./eventDraft";
export { CROSS_ITEM_KEYS, EVENT_FIELD_OF } from "./eventErrors";
export { eventTriggerOf } from "./eventTrigger";
export { EVENT_KINDS, isEventKind, kindOf } from "./kinds";
export type { EventKind, EventKindInfo } from "./kinds";
export { CHANNEL_WORDS, CHANNELS, newNotifyDraft, notifyActionOf, notifyDraftOf } from "./notify";
export type { NotifyDraft } from "./notify";
