// Who runs asks: the radios to and from the daemon's Payer, and what choosing yourself says.
import { describe, expect, it } from "vitest";
import type { Payer } from "../../../../../src/api/rooms";
import {
  formOf,
  nowWords,
  payerProblem,
  picksYou,
  samePayer,
  selfWords,
  toPayer,
} from "../../../../../src/toolpages/comms/rooms/settings/agent/payer";
import type { Runs } from "../../../../../src/toolpages/comms/rooms/settings/agent/payer";

const payer = (change: Partial<Payer> = {}): Payer => ({
  runsOn: "asker",
  member: null,
  include: [],
  exclude: [],
  ...change,
});
const members = ["me", "ana", "bo"];

describe("payer forms", () => {
  it.each<[string, Payer | null, Payer]>([
    ["nobody chose", null, payer()],
    ["each asker", payer(), payer()],
    ["the owner", payer({ runsOn: "owner", include: ["gone"] }), payer({ runsOn: "owner" })],
    [
      "one manager",
      payer({ runsOn: "member", member: "ana" }),
      payer({ runsOn: "member", member: "ana" }),
    ],
    [
      "only some, a former one dropped",
      payer({ include: ["ana", "gone"] }),
      payer({ include: ["ana"] }),
    ],
    ["all but some, kept", payer({ exclude: ["bo"] }), payer({ exclude: ["bo"] })],
  ])("%s", (_name, saved, sent) => {
    expect(toPayer(formOf(saved), members)).toEqual(sent);
  });

  it("treats never chosen as each asker, and ignores the order of ticks", () => {
    expect(samePayer(formOf(null), formOf(payer()))).toBe(true);
    const some = (include: string[]) => formOf(payer({ include }));
    expect(samePayer(some(["ana", "bo"]), some(["bo", "ana"]))).toBe(true);
    expect(samePayer(some(["ana"]), formOf(payer()))).toBe(false);
  });

  it("can't save nobody, or a member who can't be the one PC", () => {
    const only = { ...formOf(null), kind: "only" as const, include: ["gone"] };
    expect(payerProblem(only, members, ["owner"])).toBe("pick at least one");
    const demoted = formOf(payer({ runsOn: "member", member: "bo" }));
    expect(payerProblem(demoted, members, ["owner", "ana"])).toBe("pick who runs them");
  });

  it("knows when a choice names your own PC", () => {
    const owner = formOf(payer({ runsOn: "owner" }));
    expect(picksYou(owner, "me", true)).toBe(true);
    expect(picksYou(owner, "me", false)).toBe(false);
    expect(picksYou(formOf(payer({ include: ["me"] })), "me", false)).toBe(true);
  });

  it.each<[string, Runs, RegExp, RegExp]>([
    [
      "never chosen",
      { contribute: null, contributing: false },
      /and it also lets this PC run/,
      /doesn't run/,
    ],
    [
      "on, and routed here",
      { contribute: true, contributing: true },
      /already runs/,
      /^This PC runs/,
    ],
    [
      "on, but nobody's asks come here yet",
      { contribute: true, contributing: false },
      /and it makes this PC run other members' asks/,
      /doesn't run/,
    ],
    ["off", { contribute: false, contributing: false }, /set not to run/, /doesn't run/],
    ["not known", undefined, /can also let this PC run/, /Couldn't check/],
  ])("words what saving does and how things stand: %s", (_name, runs, saving, now) => {
    expect(selfWords(runs)).toMatch(saving);
    expect(nowWords(runs)).toMatch(now);
  });
});
