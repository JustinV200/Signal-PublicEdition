import { describe, expect, it } from "vitest";
import { newestSendKey } from "../../../src/shell/home/newestSendKey";
import type { LocalMessage } from "../../../src/state";

const origin = { kind: "text", text: "hi", agent: null, stop: false } as const;
const row = (extra: Partial<LocalMessage>) => ({ id: "x", ...extra }) as LocalMessage;

describe("newestSendKey", () => {
  it.each([
    ["temp row (not yet accepted)", [row({ id: "tmp1", origin })], "tmp1"],
    ["accepted row keeps the same key", [row({ id: "real9", localId: "tmp1", origin })], "tmp1"],
    ["incoming row", [row({ id: "srv1" })], null],
    ["incoming after a send", [row({ id: "tmp1", origin }), row({ id: "srv2" })], "tmp1"],
  ])("%s", (_name, messages, key) => {
    expect(newestSendKey(messages)).toBe(key);
  });
});
