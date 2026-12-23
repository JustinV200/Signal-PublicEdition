// The ceiling's tier rules match the Python readers (model_ceiling.py), and the option lists
// follow them: what the ceiling hides, and how each option reads.
import { describe, expect, it } from "vitest";
import { MODEL_CHOICES, modelSelectOptions } from "../../src/models/modelOptions";
import { isAboveCeiling, modelTier } from "../../src/models/modelTier";

describe("modelTier", () => {
  it.each([
    ["haiku", 1],
    ["sonnet[1m]", 2],
    ["claude-sonnet-5-5", 2],
    ["opusplan", 3],
    ["opus[1m]", 3],
    ["fable", 4],
    ["claude-mythos-5-2", 4],
    ["best", 4],
    ["default", 4],
    ["gpt-6", 4],
  ])("%s is tier %d", (name, tier) => {
    expect(modelTier(name)).toBe(tier);
  });

  it.each([
    ["opus", "sonnet", true],
    ["default", "haiku", false],
    ["haiku", "haiku", false],
    ["fable", null, false],
  ])("isAboveCeiling(%s, %s) is %s", (name, ceiling, expected) => {
    expect(isAboveCeiling(name, ceiling)).toBe(expected);
  });
});

describe("modelSelectOptions", () => {
  it("hides what the ceiling forbids and marks the recommended pick", () => {
    const { options, hidden } = modelSelectOptions(MODEL_CHOICES, "sonnet", "sonnet");
    expect(options.map((option) => option.label)).toEqual([
      "Use the default",
      "sonnet (recommended)",
      "haiku",
      "sonnet[1m]",
    ]);
    expect(hidden).toEqual(["best", "fable", "opus", "opus[1m]", "opusplan"]);
  });

  it("offers all nine with no ceiling", () => {
    const { options, hidden } = modelSelectOptions(MODEL_CHOICES, "sonnet", null);
    expect(options).toHaveLength(9);
    expect(hidden).toEqual([]);
    expect(options.map((option) => option.label)).toContain("sonnet (recommended)");
  });
});
