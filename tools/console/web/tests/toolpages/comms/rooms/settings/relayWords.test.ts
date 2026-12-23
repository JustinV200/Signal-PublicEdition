// The member relay's status line.
import { describe, expect, it } from "vitest";
import type { MemberRelay } from "../../../../../src/api/rooms";
import { relayStatus } from "../../../../../src/toolpages/comms/rooms/settings/relay/relayWords";

const usage = { usedBytes: 1.2e9, monthlyBytes: 2e10, spent: false };
const on: MemberRelay = {
  on: true,
  running: true,
  url: null,
  clients: 2,
  reached: true,
  error: null,
  usage,
};

describe("relayStatus", () => {
  it.each<[string, Partial<MemberRelay>, string | undefined]>([
    ["off", { on: false }, undefined],
    ["reached", {}, "relaying 2 links · 1.2 of 20 GB this month"],
    ["no caps yet", { usage: null, clients: 1 }, "relaying 1 link"],
    [
      "nobody yet",
      { reached: false },
      "on, but nobody has connected through it yet. If that stays, check the port.",
    ],
    ["an error", { running: false, error: "port taken" }, "not relaying: port taken"],
    ["at cap", { usage: { ...usage, spent: true } }, "at its cap: new links use other relays"],
    ["not up yet", { running: false, reached: false }, "starting"],
  ])("%s", (_name, change, words) => {
    expect(relayStatus({ ...on, ...change })?.words).toBe(words);
  });
});
