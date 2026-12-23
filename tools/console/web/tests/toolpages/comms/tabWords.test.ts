// Each comms page's tab words come from its own `tabWords` over the provider's JSON: an
// attention word beats a count, a count beats nothing. Fixed at Monday 14 Dec 2026, 14:00.
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import brief from "../../../src/toolpages/comms/brief/page";
import calendar from "../../../src/toolpages/comms/calendar/page";
import mail from "../../../src/toolpages/comms/mail/page";
import digest from "../../../src/toolpages/comms/mail-digest/page";
import rcs from "../../../src/toolpages/comms/rcs/page";
import rooms from "../../../src/toolpages/comms/rooms/page";

beforeEach(() => {
  vi.useFakeTimers();
  vi.setSystemTime(new Date(2026, 11, 14, 14, 0, 0));
});
afterEach(() => vi.useRealTimers());

const account = (status: string, newCount: number | null) => ({
  alias: status,
  email: "x",
  status,
  detail: "",
  new_count: newCount,
  messages: [],
  search_error: null,
});
const event = (start: string, extra: object = {}) => ({
  start,
  end: null,
  all_day: false,
  title: "t",
  calendar: "c",
  ...extra,
});
const phone = (extra: object) => ({
  paired: true,
  phone: "responding",
  daemon_running: true,
  message: "Paired and syncing.",
  warnings: [],
  ...extra,
});
const digestView = (extra: object) => ({
  has_state: true,
  last_run: { ended_at: "2026-12-14T07:00:00", failures: 0, cost_usd: null },
  running_since: null,
  needs_review: [],
  ...extra,
});
const entry = (seq: number, kind: string) => ({ seq, ref: `X${seq}`, kind, title: "t" });
const conversation = (unread: boolean) => ({ name: "Mom", is_group: false, unread });

describe("tabWords", () => {
  it.each([
    ["rooms: votes beat new", rooms, { toVote: 1, unread: 4 }, "1 to vote"],
    [
      "mail: sign-in beats new",
      mail,
      { accounts: [account("needs re-auth", null), account("ok", 4)] },
      "1 needs sign-in",
    ],
    ["mail: new", mail, { accounts: [account("ok", 4), account("ok", 2)] }, "6 new"],
    ["mail: nothing", mail, { accounts: [account("ok", 0)] }, ""],
    [
      "calendar: invite beats next",
      calendar,
      {
        events: [
          event("2026-12-14T18:30:00"),
          event("2026-12-15T10:00:00", { invite: "needsAction" }),
        ],
      },
      "1 invite",
    ],
    [
      "calendar: next today",
      calendar,
      { events: [event("2026-12-14T09:00:00"), event("2026-12-14T18:30:00")] },
      "next 18:30",
    ],
    [
      "calendar: next day",
      calendar,
      { events: [event("2026-12-14T09:00:00"), event("2026-12-16T10:00:00")] },
      "next Wed",
    ],
    [
      "texts: not paired beats unread",
      rcs,
      { phone: phone({ paired: false }), conversations: [conversation(true)] },
      "not paired",
    ],
    [
      "texts: not syncing",
      rcs,
      { phone: phone({ daemon_running: false }), conversations: [conversation(true)] },
      "not syncing",
    ],
    [
      "texts: unread",
      rcs,
      {
        phone: phone({}),
        conversations: [conversation(true), conversation(true), conversation(false)],
      },
      "2 unread",
    ],
    [
      "digest: failed beats running beats review",
      digest,
      digestView({
        last_run: { ended_at: null, failures: 2, cost_usd: null },
        running_since: "2026-12-14T13:00:00",
        needs_review: ["a.md"],
      }),
      "failed",
    ],
    [
      "digest: running beats review",
      digest,
      digestView({ running_since: "2026-12-14T13:00:00", needs_review: ["a.md"] }),
      "running",
    ],
    ["digest: review", digest, digestView({ needs_review: ["a.md", "b.md"] }), "2 to review"],
    [
      "brief: waiting beats new",
      brief,
      { through: 1, needs_you: 1, entries: [entry(2, "new"), entry(3, "waiting")] },
      "1 waiting",
    ],
    ["brief: new", brief, { through: 1, entries: [entry(2, "new"), entry(3, "done")] }, "2 new"],
    [
      "brief: an aged wait doesn't count",
      brief,
      { through: 1, needs_you: 0, entries: [entry(2, "new")], stale: [entry(1, "waiting")] },
      "1 new",
    ],
    ["brief: nothing", brief, { through: 3, entries: [entry(2, "new")] }, ""],
  ] as const)("%s", (_, page, view, words) => {
    expect(page.tabWords(view as never)).toBe(words);
  });
});
