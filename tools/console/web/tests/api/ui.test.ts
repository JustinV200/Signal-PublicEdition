// The UI choices' reply: anything unknown reads as the default, so a bad reply
// can never hide the header's usage windows by accident.
import { describe, expect, it } from "vitest";
import { parseUiPrefs } from "../../src/api";

describe("parseUiPrefs", () => {
  it.each([
    ["a saved window", { usageWindows: ["sevenDay"] }, ["sevenDay"]],
    [
      "unknown windows dropped, in fixed order",
      { usageWindows: ["sevenDay", 3, "fiveHour"] },
      ["fiveHour", "sevenDay"],
    ],
    ["not an object", "oops", ["fiveHour", "sevenDay"]],
  ] as const)("%s", (_, raw, windows) => {
    expect(parseUiPrefs(raw)).toEqual({ usageWindows: windows });
  });
});
