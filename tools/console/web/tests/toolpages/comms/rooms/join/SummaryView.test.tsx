// The "what you agree to" screen: everyone listed with whether you know them, and nothing
// confirmable without the ticks.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { Person, RoomSummary } from "../../../../../src/api/rooms";
import {
  confirmBlock,
  SummaryView,
  type SummaryState,
} from "../../../../../src/toolpages/comms/rooms/join/summary";
import { initialSummaryState } from "../../../../../src/toolpages/comms/rooms/join/summary/summaryState";
import type { RoomAction } from "../../../../../src/rooms";

const person = (key: string, name: string, over: Partial<Person>): Person => ({
  key,
  keyShort: key,
  keyFull: key.repeat(8),
  name,
  role: "member",
  label: null,
  labelText: "",
  ...over,
});

const SUMMARY: RoomSummary = {
  room: "r",
  name: "Lab",
  members: [
    person("AAAA", "Ali", { role: "owner", label: "known", labelText: "known: you share Ops" }),
    person("BBBB", "Priya", { label: "new" }),
    person("CCCC", "Sam", { label: "different_key" }),
  ],
  mode: "full_trust",
  modeLine: "",
  allows: {
    sharedFolder: true,
    roomSkills: false,
    roomAgent: true,
    requestsToYourMain: false,
    codeWipSharing: false,
    intents: true,
  },
  model: null,
  payer: { runsOn: "asker", member: null, text: "Each member pays." },
  joinReport: { automatic: [], optIn: [] },
  ipNotice: "",
  fullTrustWarning: null,
  hash: "h",
};

const EMAIL = { address: "a@b.co", isAgreed: true, isOpen: false };
const ARMED: SummaryState = {
  ...initialSummaryState(EMAIL),
  shown: { summary: SUMMARY, shownAt: -10_000 },
};
const ACTION: RoomAction = {
  isPending: false,
  outcome: null,
  run: async () => null,
  clear: () => {},
  lineRef: { current: null },
};

const render = (purpose: "join" | "opt_in") =>
  renderToStaticMarkup(
    <SummaryView
      purpose={purpose}
      state={ARMED}
      onForm={() => {}}
      action={ACTION}
      onConfirm={() => {}}
      onCancel={() => {}}
    />,
  );

describe("the summary screen", () => {
  it("lists every member with their key and whether you know it", () => {
    const html = render("join");
    for (const words of [
      "AAAA",
      "you share Ops",
      "new to you",
      "different key",
      "I know these people",
      "No room skills",
      "Code intents shared",
      "Joining shares your IP address",
      "Your own scripts and tools",
    ]) {
      expect(html).toContain(words);
    }
  });

  it("asks an opt-in for no email, IP notice or report ticks", () => {
    const html = render("opt_in");
    expect(html).not.toContain(">Email");
    expect(render("join")).toContain(">Email");
    expect(html).not.toContain("IP address");
    expect(html).not.toContain("Your own scripts and tools");
  });

  it.each<[string, "join" | "opt_in", Partial<SummaryState>, number, string | null]>([
    ["too soon", "join", {}, -9_000, "one moment"],
    ["no summary", "join", { shown: null }, 0, "one moment"],
    ["untrusted", "join", {}, 0, "tick I know these people first"],
    [
      "no email",
      "join",
      { form: { isTrusted: true, ticks: [], email: { ...EMAIL, isAgreed: false } } },
      0,
      "tick the email line first",
    ],
    [
      "opt-in needs no email",
      "opt_in",
      { form: { isTrusted: true, ticks: [], email: { ...EMAIL, isAgreed: false } } },
      0,
      null,
    ],
  ])("blocks: %s", (_, purpose, over, now, block) => {
    expect(confirmBlock(purpose, { ...ARMED, ...over }, now)).toBe(block);
  });
});
