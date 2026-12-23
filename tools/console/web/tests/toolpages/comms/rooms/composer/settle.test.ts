// What each answer to a send does to the box: empty it, keep the draft, or offer Retry.
import { afterEach, describe, expect, it, vi } from "vitest";
import { UnauthorizedError } from "../../../../../src/api";
import type { RoomsErrorCode, RoomsResult } from "../../../../../src/api/rooms";
import { SEND_LIMIT_MS, settle, UNSURE_WORDS } from "../../../../../src/rooms/act/settle";

const refused = (code: RoomsErrorCode): RoomsResult => ({
  kind: "refused",
  code,
  words: "that room has ended",
  fix: "",
  command: "",
  body: {},
});
const answer = (result: RoomsResult) => () => Promise.resolve(result);
const unsure = { kind: "kept", words: UNSURE_WORDS };

afterEach(() => vi.useRealTimers());

describe("settle", () => {
  it.each<[string, () => Promise<RoomsResult>, object]>([
    ["done", answer({ kind: "done" }), { kind: "sent" }],
    ["a timeout at the daemon", answer(refused("daemon_timeout")), unsure],
    ["a daemon fault", answer(refused("daemon_error")), unsure],
    ["no answer at all", () => Promise.reject(new TypeError("network")), unsure],
  ])("%s", async (_, call, expected) => {
    await expect(settle(call)).resolves.toEqual(expected);
  });

  it("throws a definite refusal's words, so the box offers Retry", async () => {
    await expect(settle(answer(refused("refused")))).rejects.toThrow("that room has ended");
  });

  it("keeps the draft when the call never settles", async () => {
    vi.useFakeTimers();
    const result = settle(() => new Promise<RoomsResult>(() => {}));
    await vi.advanceTimersByTimeAsync(SEND_LIMIT_MS);
    await expect(result).resolves.toEqual(unsure);
  });

  it("passes a 401 on", async () => {
    const call = () => Promise.reject(new UnauthorizedError());
    await expect(settle(call)).rejects.toBeInstanceOf(UnauthorizedError);
  });
});
