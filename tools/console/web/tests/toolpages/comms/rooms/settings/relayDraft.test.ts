// The relay addresses as typed: what is refused (naming the line) and what is sent.
import { describe, expect, it } from "vitest";
import {
  relayProblem,
  toRelays,
} from "../../../../../src/toolpages/comms/rooms/settings/side/relayDraft";
import type { RelayMode } from "../../../../../src/toolpages/comms/rooms/settings/side/relayDraft";

const nine = Array.from({ length: 9 }, (_, i) => `https://r${i}.example`).join("\n");

describe("relay form", () => {
  it.each<[string, RelayMode, string, string | null, string[]]>([
    ["public sends none", "public", "junk", null, []],
    ["blank lines dropped", "custom", " https://a.b \n\n", null, ["https://a.b"]],
    ["none", "custom", "\n", "list at least one relay address", []],
    ["plain http", "custom", "https://a.b\nhttp://c.d", "line 2 must start with https://", []],
    ["too long", "custom", `https://${"a".repeat(250)}`, "line 1 is over 256 characters", []],
    ["nine", "public_then_custom", nine, "at most 8 relay addresses", []],
  ])("%s", (_name, mode, text, problem, urls) => {
    expect(relayProblem({ mode, text })).toBe(problem);
    if (problem === null) expect(toRelays({ mode, text })).toEqual({ mode, urls });
  });
});
