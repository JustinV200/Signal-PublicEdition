// The form's screen words, read from server-rendered markup (the test environment has no DOM to
// click in): a wrong field is announced under its control, an Edit with nothing changed can't be
// saved, and the Save and Test run results read as ds7 3.7 words them.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { ActionSection } from "../../../../src/toolpages/schedule/scheduler/form/ActionSection";
import { TriggerSection } from "../../../../src/toolpages/schedule/scheduler/form/TriggerSection";
import type { EventOptions } from "../../../../src/toolpages/schedule/scheduler/form/events";
import type { PreviewState } from "../../../../src/toolpages/schedule/scheduler/form/hooks/usePreview";
import { ScheduleForm } from "../../../../src/toolpages/schedule/scheduler/form/ScheduleForm";
import { itemOf } from "../../../../src/toolpages/schedule/scheduler/form/model/toItem";
import { newDraft } from "../../../../src/toolpages/schedule/scheduler/form/model/draft";
import type { FormDraft } from "../../../../src/toolpages/schedule/scheduler/form/model/draft";
import {
  MAX_SUMMARY_CHARS,
  saveOutcome,
  summaryOf,
  testResultWords,
  testStartOutcome,
} from "../../../../src/toolpages/schedule/scheduler/form/model/resultWords";
import type { SchedulerView } from "../../../../src/toolpages/schedule/scheduler/data/types";
import { profileFor } from "../../../../src/toolpages/schedule/scheduler/form/sources";
import { ITEM, V2_ROWS, makeRow } from "./fixture";

const VIEW: SchedulerView = {
  rows: [],
  check: { ok: true, words: "daemon running", fix: "", command: "" },
  approval: { state: "approved", approvedAt: null, error: "" },
  commands: {},
  caps: {
    globalRunsPerHour: 30,
    minIntervalMinutes: 5,
    catchupHours: 12,
    fiveHourPct: 90,
    weeklyPct: 90,
  },
  platform: "windows",
  failedSources: [],
};
const CRON_WORDS = "The hour 25 is out of range (0 to 23).";
const OPTIONS: EventOptions = {
  accounts: {
    status: "ready",
    accounts: [{ alias: "personal", email: "alex@example.com" }],
    error: "",
  },
  rooms: { rooms: { status: "ready", data: [] }, members: { status: "idle" } },
  agents: [{ id: "mgr-1", name: "Docs" }],
  tools: [{ id: "mail", name: "Mail" }],
  schedules: [{ id: "s-1a2b3c4d", name: "Morning brief" }],
  commands: { "usage-show": ["usage", "show"] },
  isApproved: true,
  caps: VIEW.caps,
};
const OK_PREVIEW: PreviewState = {
  status: "ok",
  describe: "x",
  nextRuns: [],
  checked: { method: "poll", minutes: 10 },
  errors: {},
  failure: "",
};
const SUBSCRIBE = { method: "subscribe" } as const;
const eventMarkup = (patch: Partial<FormDraft>, preview: PreviewState, options = OPTIONS) =>
  renderToStaticMarkup(
    <TriggerSection
      draft={{ ...newDraft(), triggerMode: "event", ...patch }}
      set={() => {}}
      errors={{}}
      preview={preview}
      minIntervalMinutes={5}
      eventOptions={options}
    />,
  );

// [kind, the labels it shows, how it's checked]
const EVENT_FIELD_CASES: Array<[string, string[], PreviewState["checked"]]> = [
  ["mail", ["Account", "Search"], OK_PREVIEW.checked],
  ["text", ["From", "Containing words"], OK_PREVIEW.checked],
  [
    "room_message",
    ["Room", "Sender", "Only when you're mentioned", "Containing"],
    OK_PREVIEW.checked,
  ],
  ["calendar", ["Minutes before", "Matching title"], OK_PREVIEW.checked],
  ["github", ["Repo", "PR number or branch"], OK_PREVIEW.checked],
  ["file", ["Path"], OK_PREVIEW.checked],
  ["web", ["URL"], OK_PREVIEW.checked],
  ["threshold", ["Allowed command", "Field", "Goes", "Value"], OK_PREVIEW.checked],
  ["agent_finished", ["Agent"], SUBSCRIBE],
  ["agent_approval", ["Agent"], SUBSCRIBE],
  ["usage_near_limit", ["Window", "At"], OK_PREVIEW.checked],
  ["tool_down", ["Tool"], OK_PREVIEW.checked],
  ["item_done", ["Schedule", "When it"], SUBSCRIBE],
];

describe("the schedule form", () => {
  it("announces a wrong field under its control, and says there is no preview", () => {
    const markup = renderToStaticMarkup(
      <TriggerSection
        draft={{ ...newDraft(), schedule: "cron", cron: "0 25 * * *" }}
        set={() => {}}
        errors={{ cron: CRON_WORDS }}
        preview={{
          status: "invalid",
          describe: "",
          nextRuns: [],
          checked: null,
          errors: {},
          failure: "",
        }}
        minIntervalMinutes={5}
        eventOptions={OPTIONS}
      />,
    );
    expect(markup).toMatch(/<input[^>]*id="sched-cron"[^>]*aria-invalid="true"/);
    expect(markup).toMatch(/aria-describedby="sched-cron-hint sched-cron-error"/);
    expect(markup.slice(markup.indexOf('id="sched-cron-error"'))).toContain(CRON_WORDS);
    expect(markup).toContain("No preview until the fields are fixed.");
  });

  it("opens Edit with the item's words and keeps Save off until something changes", () => {
    const row = makeRow({
      item: {
        ...ITEM,
        trigger: { kind: "time", schedule: "daily", time: "08:00" },
        action: { kind: "prompt_main", prompt: "hi" },
      },
    });
    const markup = renderToStaticMarkup(
      <ScheduleForm mode="edit" row={row} view={VIEW} onClose={() => {}} onSaved={() => {}} />,
    );
    expect(markup).not.toContain("unsaved changes");
    expect(markup).toMatch(/<button[^>]*disabled=""[^>]*title="nothing changed"/);
  });

  it("words a save refusal, a save, and a test run", () => {
    const refused = saveOutcome(
      { ok: false, errors: { "trigger.cron": "bad", "action.prompt": "Fill this in." }, error: "" },
      "x",
    );
    expect(refused.words).toBe("✗ Not saved: 2 fields need fixing");
    expect(refused.byField).toEqual({ cron: "bad", prompt: "Fill this in." });
    const saved = saveOutcome(
      { ok: true, request: null, item: { id: "s-1a2b3c4d", name: "" } },
      "Weekdays at 8:00 AM, prompt to Main",
    );
    expect([saved.words, saved.itemId]).toEqual([
      "✓ Saved: Weekdays at 8:00 AM, prompt to Main.",
      "s-1a2b3c4d",
    ]);
    const queued = testStartOutcome({
      ok: true,
      request: { requestId: "r-0123456789ab", queuedAt: "" },
      item: null,
    });
    expect(queued.requestId).toBe("r-0123456789ab");
    const skipped = testResultWords({
      at: "",
      itemId: "",
      trigger: "",
      result: "skipped",
      reason: "near the usage limit",
      link: null,
      event: null,
    });
    expect(skipped).toBe("○ Test run skipped: near the usage limit");
  });

  it("cuts a long summary to the route's 200 characters, and an empty Stop box isn't 'never'", () => {
    const long = summaryOf({ ...newDraft(), name: "x".repeat(300) }, "");
    expect(long).toHaveLength(MAX_SUMMARY_CHARS);
    expect(itemOf({ ...newDraft(), stop: "on" }, "new").limits).toEqual({ end_date: "" });
    expect(itemOf({ ...newDraft(), stop: "after" }, "new").limits).toEqual({ max_runs: "" });
  });

  it.each(EVENT_FIELD_CASES)(
    "the %s event shows its fields and how it's checked",
    (kind, labels, checked) => {
      const markup = eventMarkup(
        { eventKind: kind as FormDraft["eventKind"] },
        { ...OK_PREVIEW, checked },
      );
      // Markup escapes the apostrophe.
      for (const label of labels) expect(markup).toContain(`>${label.replace("'", "&#x27;")}<`);
      const isPolled = checked?.method === "poll";
      expect(markup.includes("Check every")).toBe(isPolled);
      expect(markup.includes("Checked every 10 minutes:")).toBe(isPolled);
      expect(markup.includes("Arrives as it happens:")).toBe(!isPolled);
      expect(markup).not.toContain("Next runs:");
      expect(markup).toContain("count once");
      expect(markup.includes("running chain stops after 5 links")).toBe(kind === "item_done");
    },
  );

  it("the Event select is a typeahead on the chosen kind", () => {
    const markup = eventMarkup({}, OK_PREVIEW);
    expect(markup).toMatch(
      /<input id="sched-event"[^>]*role="combobox"[^>]*value="New mail matching a search"/,
    );
    expect(markup).not.toContain("Not yet available");
    expect(markup).not.toMatch(/<input[^>]*name="sched-trigger"[^>]*disabled/);
  });

  it.each([
    [
      "reading",
      { status: "reading" as const, accounts: [], error: "" },
      [/<select[^>]*id="sched-mail-account"[^>]*disabled=""/, /Reading the mail accounts…/],
    ],
    [
      "failed",
      { status: "failed" as const, accounts: [], error: "not signed in" },
      [/<input[^>]*id="sched-mail-account"/, /Couldn&#x27;t read the mail accounts: not signed in/],
    ],
    ["ready", OPTIONS.accounts, [/>personal \(alex@example.com\)</]],
  ])("mail accounts: %s", (_name, accounts, patterns) => {
    const markup = eventMarkup({}, OK_PREVIEW, { ...OPTIONS, accounts });
    for (const pattern of patterns) expect(markup).toMatch(pattern);
  });

  it("Notify is offered on events only, with its channels and the hand-to-Main switch", () => {
    const sectionMarkup = (patch: Partial<FormDraft>) =>
      renderToStaticMarkup(
        <ActionSection
          draft={{ ...newDraft(), ...patch }}
          set={() => {}}
          errors={{}}
          view={VIEW}
        />,
      );
    expect(sectionMarkup({ triggerMode: "time" })).not.toContain("Notify me");
    // An existing time + notify item (Main can make one) keeps its action in the select.
    expect(sectionMarkup({ triggerMode: "time", actionKind: "notify" })).toContain(
      '<option value="notify" selected="">Notify me</option>',
    );
    const markup = sectionMarkup({ triggerMode: "event", actionKind: "notify" });
    expect(markup).toContain('<option value="notify" selected="">Notify me</option>');
    for (const label of ["Phone", "Voice", "Brief"])
      expect(markup).toMatch(new RegExp(`<input type="checkbox"[^>]*/>${label}</label>`));
    expect(markup).toContain('id="sched-notify-text"');
    expect(markup).toMatch(/role="switch"[^>]*aria-label="Also hand the event to Main"/);
  });

  it("a looping chain's reason sits under the field", () => {
    const loop = "This chain would loop back to itself (A → B → A).";
    const markup = renderToStaticMarkup(
      <TriggerSection
        draft={{ ...newDraft(), triggerMode: "event", eventKind: "item_done" }}
        set={() => {}}
        errors={{ chainItem: loop }}
        preview={OK_PREVIEW}
        minIntervalMinutes={5}
        eventOptions={OPTIONS}
      />,
    );
    expect(markup).toMatch(/<select[^>]*id="sched-chain-item"[^>]*aria-invalid="true"/);
    expect(markup).toMatch(/id="sched-chain-item-error"[^>]*>.*A → B → A/);
  });

  it("a setup daily Edit: a box per time, locked sections in words, no test run", () => {
    const row = V2_ROWS.setupDaily;
    const markup = renderToStaticMarkup(
      <ScheduleForm
        mode="edit"
        row={row}
        profile={profileFor(row, { agentName: "", platform: "windows" })}
        view={VIEW}
        onClose={() => {}}
        onSaved={() => {}}
      />,
    );
    const words = ["Time 1", "Time 2", "Time 3", "Add a time", "Setup names its tasks."];
    for (const text of words) expect(markup).toContain(text);
    expect(markup).not.toContain("Test run now");
    expect(markup).toContain("so there&#x27;s no test run.");
    expect(markup).toMatch(/<fieldset[^>]*disabled=""[^>]*><legend[^>]*>Limits/);
  });

  it("How it's checked is never empty, before the preview answers", () => {
    const checking: PreviewState = { ...OK_PREVIEW, status: "checking", checked: null };
    const mail = eventMarkup({ eventKind: "mail", everyMinutes: "" }, checking);
    expect(mail).toContain("Checked every 10 minutes");
    expect(mail).toContain("5 minutes or more; empty: 10");
    expect(eventMarkup({ eventKind: "item_done" }, checking)).toContain(
      "the scheduler sees the moment that schedule&#x27;s run ends",
    );
  });

  it("the Days field has a Weekdays button", () => {
    const draft = { ...newDraft(), schedule: "weekly" as const };
    const props = { draft, set: () => {}, errors: {}, preview: OK_PREVIEW };
    const markup = renderToStaticMarkup(
      <TriggerSection {...props} minIntervalMinutes={5} eventOptions={OPTIONS} />,
    );
    expect(markup).toMatch(/<button[^>]*>Weekdays<\/button>/);
  });
});
