// The event and notify draft model: each kind's draft becomes the scheduler's trigger and reads
// back, notify becomes its action and back, and the event error keys land where they should.
import { describe, expect, it } from "vitest";
import {
  draftOf,
  newDraft,
  withTriggerMode,
} from "../../../../../src/toolpages/schedule/scheduler/form/model/draft";
import type { FormDraft } from "../../../../../src/toolpages/schedule/scheduler/form/model/draft";
import { splitErrors } from "../../../../../src/toolpages/schedule/scheduler/form/model/errorFields";
import { saveOutcome } from "../../../../../src/toolpages/schedule/scheduler/form/model/resultWords";
import {
  actionOf,
  itemOf,
  triggerOf,
} from "../../../../../src/toolpages/schedule/scheduler/form/model/toItem";
import { ITEM } from "../fixture";

const eventDraft = (patch: Partial<FormDraft>): FormDraft => ({
  ...newDraft(),
  triggerMode: "event",
  ...patch,
});

const ROOM_ID = "7f3a".repeat(16);
const SENDER_KEY = "5b0d".repeat(16);

const KIND_CASES: Array<[string, Partial<FormDraft>, Record<string, unknown>]> = [
  [
    "mail",
    { mailAccount: "personal", mailQuery: "from:landlord invoice" },
    { kind: "mail", account: "personal", query: "from:landlord invoice", every_minutes: 10 },
  ],
  [
    "text with one box blank",
    { eventKind: "text", textFrom: "Mom", everyMinutes: "15" },
    { kind: "text", contact: "Mom", every_minutes: 15 },
  ],
  [
    "room message, all blank",
    { eventKind: "room_message" },
    { kind: "room_message", every_minutes: 10 },
  ],
  [
    "room message, every filter",
    {
      eventKind: "room_message",
      room: ROOM_ID,
      sender: SENDER_KEY,
      mentionOnly: true,
      roomWords: " ai ",
    },
    {
      kind: "room_message",
      room: ROOM_ID,
      sender: SENDER_KEY,
      mention_only: true,
      contains: " ai ",
      every_minutes: 10,
    },
  ],
  [
    "calendar without a title",
    { eventKind: "calendar", everyMinutes: "5" },
    { kind: "calendar", minutes_before: 15, every_minutes: 5 },
  ],
  [
    "calendar with a title",
    { eventKind: "calendar", calTitle: "standup", everyMinutes: "5" },
    { kind: "calendar", minutes_before: 15, title_has: "standup", every_minutes: 5 },
  ],
  [
    "github by PR",
    { eventKind: "github", ghRepo: "octocat/hello-world", ghRef: "42" },
    { kind: "github", repo: "octocat/hello-world", pr: 42, every_minutes: 10 },
  ],
  [
    "github by branch",
    { eventKind: "github", ghRepo: "octocat/hello-world", ghRef: "main" },
    { kind: "github", repo: "octocat/hello-world", branch: "main", every_minutes: 10 },
  ],
  [
    "file",
    { eventKind: "file", filePath: "~/Downloads/report.pdf" },
    { kind: "file", path: "~/Downloads/report.pdf", every_minutes: 10 },
  ],
  [
    "web",
    { eventKind: "web", webUrl: "https://example.com/status", everyMinutes: "30" },
    { kind: "web", url: "https://example.com/status", every_minutes: 30 },
  ],
  [
    "threshold above",
    { eventKind: "threshold", thCommand: "usage-show", thField: "five_hour.pct", thValue: "80" },
    {
      kind: "threshold",
      command: "usage-show",
      field: "five_hour.pct",
      above: 80,
      every_minutes: 10,
    },
  ],
  [
    "threshold below a decimal",
    {
      eventKind: "threshold",
      thCommand: "usage-show",
      thField: "five_hour.pct",
      thSide: "below",
      thValue: "-2.5",
    },
    {
      kind: "threshold",
      command: "usage-show",
      field: "five_hour.pct",
      below: -2.5,
      every_minutes: 10,
    },
  ],
  [
    "agent finished",
    { eventKind: "agent_finished" },
    { kind: "agent_finished", agent: "any_manager" },
  ],
  [
    "agent approval",
    { eventKind: "agent_approval", agent: "main" },
    { kind: "agent_approval", agent: "main" },
  ],
  [
    "usage without a percent",
    { eventKind: "usage_near_limit" },
    { kind: "usage_near_limit", window: "five_hour", every_minutes: 10 },
  ],
  [
    "usage with a percent",
    { eventKind: "usage_near_limit", usageWindow: "either", usagePct: "90" },
    { kind: "usage_near_limit", window: "either", at_pct: 90, every_minutes: 10 },
  ],
  ["tool down", { eventKind: "tool_down" }, { kind: "tool_down", tool: "any", every_minutes: 10 }],
  [
    "item done",
    { eventKind: "item_done", chainItem: "s-1a2b3c4d", chainWhen: "either" },
    { kind: "item_done", item: "s-1a2b3c4d", when: "either" },
  ],
];

describe("event drafts", () => {
  it.each(KIND_CASES)(
    "%s: the draft becomes the scheduler's trigger and reads back",
    (_name, patch, json) => {
      expect(triggerOf(eventDraft(patch))).toEqual(json);
      const back = draftOf({
        ...ITEM,
        trigger: json,
        action: { kind: "prompt_main", prompt: "x" },
      });
      expect(back?.triggerMode).toBe("event");
      expect(triggerOf(back as FormDraft)).toEqual(json);
    },
  );

  it.each([
    { room: 5 },
    { room: "" },
    { sender: null },
    { contains: ["x"] },
    { mention_only: "yes" },
  ])("a room filter the form can't read refuses Edit: %j", (filter) => {
    const trigger = { kind: "room_message", ...filter };
    expect(draftOf({ ...ITEM, trigger, action: { kind: "prompt_main", prompt: "x" } })).toBeNull();
  });

  it("notify becomes its action and back, and a Time trigger drops it", () => {
    const notify = eventDraft({
      actionKind: "notify",
      channels: ["brief", "phone"],
      notifyText: "New invoice",
    });
    const action = { kind: "notify", channels: ["phone", "brief"], text: "New invoice" };
    expect(actionOf(notify)).toEqual(action);
    expect(actionOf({ ...notify, handToMain: true })).toEqual({ ...action, hand_to_main: true });

    const saved = { ...ITEM, trigger: triggerOf(notify), action };
    const back = draftOf(saved) as FormDraft;
    expect(itemOf(back, "edit")).toMatchObject({ trigger: saved.trigger, action });
    expect(withTriggerMode(back, "time")).toEqual({
      triggerMode: "time",
      actionKind: "prompt_main",
    });
    expect(draftOf({ ...ITEM, action: { kind: "message_agent" } })).toBeNull();
  });

  it("event error keys land on their fields, and a loop reads in the status line", () => {
    const { byField } = splitErrors({
      "trigger.pr": "a",
      "trigger.below": "b",
      "trigger.every_minutes": "c",
      "action.channels": "d",
      "trigger.room": "e",
      "trigger.sender": "f",
      "trigger.mention_only": "g",
      "trigger.contains": "h",
    });
    expect(byField).toEqual({
      ghRef: "a",
      thValue: "b",
      everyMinutes: "c",
      channels: "d",
      room: "e",
      sender: "f",
      mentionOnly: "g",
      roomWords: "h",
    });
    expect(splitErrors({ "trigger.branch": "e" }).byField).toEqual({ ghRef: "e" });

    const LOOP = "This chain would loop back to itself.";
    const loop = saveOutcome({ ok: false, errors: { "trigger.item": LOOP }, error: "" }, "");
    expect(loop.words).toBe(`✗ Not saved: ${LOOP}`);
    expect(loop.byField.chainItem).toBe(LOOP);
    const two = saveOutcome(
      { ok: false, errors: { "trigger.item": LOOP, "action.text": "Fill this in." }, error: "" },
      "",
    );
    expect(two.words).toBe("✗ Not saved: 2 fields need fixing");
    const feed = "This would feed itself.";
    const self = saveOutcome({ ok: false, errors: { "trigger.agent": feed }, error: "" }, "");
    expect(self.words).toBe(`✗ Not saved: ${feed}`);
  });
});
