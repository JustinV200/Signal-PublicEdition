// A failed check's context runs that tool's live check, and names only folders that exist.
import { describe, expect, it } from "vitest";
import { contextText } from "../../../src/context";
import { healthContext } from "../../../src/views/setup/health/healthContext";
import type { HealthItem } from "../../../src/views/setup/health/healthWords";

const DOWN: HealthItem = {
  key: "tool-mail",
  name: "Gmail",
  look: { mark: "cross", label: "Down" },
  tone: "bad",
  words: "sign-in unreadable",
  note: "",
  fix: "Sign in again.",
  command: "mail add personal",
};
const textOf = (item: HealthItem) =>
  contextText(healthContext(item), { now: new Date(0), folder: null });

describe("a health check's context", () => {
  it("asks for the tool's live check, since plain `setup status` only knows setup's progress", () => {
    const text = textOf(DOWN);
    expect(text).toContain("setup status --json --only mail");
    expect(text).toContain("tools/mail/");
    expect(text).toContain("It changes something, so ask the owner first: mail add personal");
  });

  it("names no folder for a tool without one", () => {
    expect(textOf({ ...DOWN, key: "tool-copytone" })).not.toContain("tools/copytone");
  });
});
