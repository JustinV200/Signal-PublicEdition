// The event kinds the form can build (the scheduler's `triggers/signal` and `triggers/world`
// kinds): their select words, group, and whether the scheduler polls them (they then take
// `every_minutes`). Pure.

export type EventKind =
  | "mail"
  | "text"
  | "room_message"
  | "calendar"
  | "github"
  | "file"
  | "web"
  | "threshold"
  | "agent_finished"
  | "agent_approval"
  | "usage_near_limit"
  | "tool_down"
  | "item_done";

export interface EventKindInfo {
  kind: EventKind;
  group: "Outside Signal" | "Inside Signal";
  label: string;
  /** Polled kinds carry `every_minutes`; the others are told as it happens. */
  isPolled: boolean;
}

/** In the select's order. */
export const EVENT_KINDS: ReadonlyArray<EventKindInfo> = [
  { kind: "mail", group: "Outside Signal", label: "New mail matching a search", isPolled: true },
  { kind: "text", group: "Outside Signal", label: "A text message", isPolled: true },
  {
    kind: "room_message",
    group: "Outside Signal",
    label: "A room message arrives",
    isPolled: true,
  },
  { kind: "calendar", group: "Outside Signal", label: "A calendar event is near", isPolled: true },
  { kind: "github", group: "Outside Signal", label: "A PR or CI run changes", isPolled: true },
  { kind: "file", group: "Outside Signal", label: "A file appears or changes", isPolled: true },
  { kind: "web", group: "Outside Signal", label: "A web page changes", isPolled: true },
  {
    kind: "threshold",
    group: "Outside Signal",
    label: "A value crosses a threshold",
    isPolled: true,
  },
  { kind: "agent_finished", group: "Inside Signal", label: "An agent finishes", isPolled: false },
  {
    kind: "agent_approval",
    group: "Inside Signal",
    label: "An agent needs approval",
    isPolled: false,
  },
  {
    kind: "usage_near_limit",
    group: "Inside Signal",
    label: "Usage is near the limit",
    isPolled: true,
  },
  { kind: "tool_down", group: "Inside Signal", label: "A tool goes down", isPolled: true },
  {
    kind: "item_done",
    group: "Inside Signal",
    label: "Another schedule finishes or fails",
    isPolled: false,
  },
];

/** Whether `value` is one of the kinds the form builds. */
export function isEventKind(value: unknown): value is EventKind {
  return EVENT_KINDS.some((info) => info.kind === value);
}

/** The info for `kind`. */
export function kindOf(kind: EventKind): EventKindInfo {
  return EVENT_KINDS.find((info) => info.kind === kind) as EventKindInfo;
}
