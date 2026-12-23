// The scheduler wire's new pieces: how an event is checked, the event a run carries, and the
// mail accounts. None of them may throw on a bad shape.
import { describe, expect, it } from "vitest";
import {
  parseHistory,
  parseMailAccounts,
  parsePreview,
  parseSetupTaskReply,
} from "../../../src/api/scheduler/parse";

const preview = (checked: unknown) => parsePreview({ ok: true, describe: "x", checked });
const runWith = (event: unknown) => parseHistory({ runs: [{ at: "t", event }] })[0].event;

describe("scheduler wire", () => {
  it.each([
    [
      { method: "poll", minutes: 10 },
      { method: "poll", minutes: 10 },
    ],
    [{ method: "subscribe" }, { method: "subscribe" }],
    [{ method: "poll", minutes: 0 }, null],
    [{ method: "poll", minutes: "10" }, null],
    ["poll", null],
  ])("preview checked %j", (raw, expected) => {
    expect(preview(raw)).toMatchObject({ checked: expected });
  });

  it.each([
    [
      { title: "New mail", payload: "{}", cut: true },
      { title: "New mail", payload: "{}", isCut: true },
    ],
    [{ title: "T" }, { title: "T", payload: null, isCut: false }],
    ["x", null],
    [{ payload: "p" }, null],
  ])("history event %j", (raw, expected) => {
    expect(runWith(raw)).toEqual(expected);
  });

  it.each([
    [
      { ok: true, messages: ["done", 3] },
      { ok: true, messages: ["done"] },
    ],
    [{ ok: true }, { ok: true, messages: [] }],
    [
      { ok: false, messages: ["x"] },
      { ok: false, messages: [] },
    ],
    ["x", { ok: false, messages: [] }],
  ])("setup task reply %j", (raw, expected) => {
    expect(parseSetupTaskReply(raw)).toEqual(expected);
  });

  it("mail accounts drop rows without an alias and keep only alias and email", () => {
    const raw = {
      accounts: [{ alias: "a", email: "a@x", status: "ok" }, { email: "b" }, { alias: "c" }],
    };
    expect(parseMailAccounts(raw)).toEqual([
      { alias: "a", email: "a@x" },
      { alias: "c", email: "" },
    ]);
    expect(parseMailAccounts(null)).toEqual([]);
  });
});
