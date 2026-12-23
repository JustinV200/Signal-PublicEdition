// The mail filter's rules: what a stored value means, which rows pass and the words and counts.
import { describe, expect, it } from "vitest";
import {
  ALL_MAIL,
  effectiveFilter,
  keepActivityRow,
  parseMailFilter,
} from "../../../../src/toolpages/comms/mail/filter/filterModel";
import {
  accountOptions,
  directionOptions,
  filterWords,
} from "../../../../src/toolpages/comms/mail/filter/filterWords";
import type { MailAccount } from "../../../../src/toolpages/comms/mail/parse";

const account = (alias: string, extra: Partial<MailAccount>): MailAccount => ({
  alias,
  email: "",
  status: "ok",
  detail: "",
  newCount: 0,
  messages: [],
  searchError: null,
  sentCount: 0,
  sentError: null,
  ...extra,
});
const ACCOUNTS = [
  account("personal", { newCount: 5, sentCount: 2 }),
  account("alt", { sentCount: 1 }),
  account("school", { status: "needs re-auth", newCount: null, sentCount: null }),
];
const personalIn = { account: "personal", direction: "in" } as const;

describe("parseMailFilter", () => {
  it.each([
    [null, ALL_MAIL],
    ["x", ALL_MAIL],
    [{ account: 5, direction: "sideways" }, ALL_MAIL],
    [personalIn, personalIn],
  ])("%j", (raw, expected) => {
    expect(parseMailFilter(raw)).toEqual(expected);
  });
});

describe("effectiveFilter", () => {
  it("forgets a removed account, keeps one when nothing was read, and is stable", () => {
    const gone = { account: "work", direction: "out" } as const;
    expect(effectiveFilter(gone, ACCOUNTS)).toEqual({ account: null, direction: "out" });
    expect(effectiveFilter(gone, [])).toBe(gone);
    expect(effectiveFilter(personalIn, ACCOUNTS)).toBe(personalIn);
  });
});

describe("keepActivityRow", () => {
  const rows = [
    { kind: "mail", text: "", tags: { account: "personal", direction: "in" } },
    { kind: "mail", text: "", tags: { account: "personal", direction: "out" } },
    { kind: "mail", text: "", tags: { account: "school", direction: "in" } },
    { kind: "saved", text: "" },
  ];
  it.each([
    [personalIn, [true, false, false, false]],
    [ALL_MAIL, [true, true, true, true]],
  ])("%j", (filter, expected) => {
    expect(rows.map((row) => keepActivityRow(filter, row))).toEqual(expected);
  });
});

describe("words and counts", () => {
  it("says the filter and counts each option under the other filter", () => {
    expect(filterWords(personalIn)).toBe("personal · inbound");
    expect(filterWords(ALL_MAIL)).toBe("all accounts · inbound and sent");
    expect(accountOptions(ACCOUNTS, "out").map((o) => o.label)).toEqual([
      "All accounts (3)",
      "personal (2)",
      "alt (1)",
      "school (needs sign-in)",
    ]);
    expect(directionOptions(ACCOUNTS, "personal").map((o) => o.label)).toEqual([
      "Both (7)",
      "Inbound (5)",
      "Sent (2)",
    ]);
  });
});
