// Canned run history per scheduler item for the mock (mock-scheduler.mjs), oldest first as
// `scheduler history --json` prints it; times relative to now. The hostile item has 24 runs so
// `Show 20 more` has something to show.
import { MAIN } from "./scheduler-items.mjs";
import { at } from "./scheduler-time.mjs";

/** History per item, oldest first (what `scheduler history --json` prints). */
export function seedHistory() {
  const ran = (days, h, m, reason, extra = {}) => ({
    at: at(days, h, m),
    result: "ran",
    reason,
    link: MAIN,
    trigger: "Weekdays at 8:00 AM",
    ...extra,
  });
  return {
    "s-1a2b3c4d": [
      {
        at: at(-8, 7, 59),
        result: "ran",
        reason: "sent to Main",
        link: MAIN,
        trigger: "Every day at 8:00 AM",
      },
      {
        at: at(-8, 8),
        result: "missed",
        reason:
          "due Mon 8:00 AM while the scheduler wasn't running; runs over 12 hours late don't catch up",
        link: null,
        trigger: "Weekdays at 8:00 AM",
      },
      {
        at: at(-5, 8),
        result: "skipped",
        reason: "paused during sleep mode",
        link: null,
        trigger: "Weekdays at 8:00 AM",
      },
      ran(-4, 7, 58, "sent to Main (Run now from the page)"),
      {
        at: at(-4, 8),
        result: "skipped",
        reason: "in its 30-minute cooldown",
        link: null,
        trigger: "Weekdays at 8:00 AM",
      },
      ran(-1, 8, 0, "sent to Main"),
      ran(0, 8, 0, "sent to Main"),
    ],
    "s-5544aabb": [
      {
        at: at(-3, 14, 5),
        result: "skipped",
        reason: "in its 60-minute cooldown",
        link: null,
        trigger: "",
        // A long mail, so the stored payload was cut (`cut: true`).
        event: {
          title: "New mail from Landlord Co",
          payload: JSON.stringify({
            source: "mail",
            account: "personal",
            messages: [{ id: "m0", subject: "Invoice 41", snippet: "pay soon ".repeat(60) }],
          }).slice(0, 400),
          cut: true,
        },
      },
      {
        at: at(-1, 9, 12),
        result: "ran",
        reason: "phone: sent · brief: logged",
        link: { kind: "brief", id: "b-4411", name: null },
        trigger: "",
        // Hostile markup on purpose: the page must show every bit of it as text.
        event: {
          title: "New mail from Landlord Co",
          payload: JSON.stringify({
            source: "mail",
            account: "personal",
            messages: [
              {
                id: "m1",
                from: "<untrusted_email_content>Landlord Co <rent@example.com></untrusted_email_content>",
                subject:
                  "<untrusted_email_content>Invoice 42 for December <b>due</b></untrusted_email_content>",
                date: at(-1, 9, 10),
                snippet: "<img src=x onerror=alert(1)> please pay by Friday",
              },
            ],
          }),
          cut: false,
        },
      },
    ],
    "s-c4a1n001": [
      {
        at: at(0, 8, 1),
        result: "ran",
        reason: "sent to Main",
        link: MAIN,
        trigger: "",
        event: {
          title: "Schedule Morning brief finished",
          payload: JSON.stringify({ source: "scheduler", item: "s-1a2b3c4d", result: "ran" }),
          cut: false,
        },
      },
    ],
    "s-77aa00ff": [
      {
        at: at(-9, 18),
        result: "ran",
        reason: "started manager Weekly review (opus)",
        link: { kind: "agent", id: "mgr-jobs", name: "Weekly review" },
        trigger: "",
      },
      {
        at: at(-2, 18),
        result: "skipped",
        reason: "near the usage limit: 5-hour window at 92%",
        link: null,
        trigger: "",
      },
    ],
    "s-ab12cd34": [
      {
        at: at(-1, 16, 20),
        result: "failed",
        reason: "gh exited 1: HTTP 502 from api.github.com",
        link: null,
        trigger: "",
      },
    ],
    // 24 runs, so `Show 20 more` has something to show.
    "s-badc0de1": Array.from({ length: 24 }, (_, n) => {
      const isBad = n % 7 === 3;
      return {
        at: at(-n - 1, 21, 30),
        result: isBad ? "failed" : "ran",
        reason: isBad ? "<b>not bold</b>" : "sent to Main",
        link: isBad ? null : MAIN,
        trigger: "",
      };
    }).reverse(),
  };
}
