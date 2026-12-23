// A skill's source reads as a shape and a word, in the composer and in Settings alike.
import { describe, expect, it } from "vitest";
import { sourceLook } from "../../src/skills";

describe("sourceLook", () => {
  it.each([
    ["repo", "square", "Signal"],
    ["user", "disc", "Yours"],
    ["plugin claude-code@official", "diamond", "Plugin: claude-code"],
    ["plugin solo", "diamond", "Plugin: solo"],
    ["weird", "diamond", "weird"],
  ])("%s", (source, shape, word) => {
    expect(sourceLook(source)).toEqual({ shape, word });
  });
});
