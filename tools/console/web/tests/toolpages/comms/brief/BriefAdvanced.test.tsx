// A4-07 regression: the brief's Prompt hook row says whether the hook is added to Claude Code,
// from the check row's `wired`, and says nothing about it before the first status read.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { ToolHealth } from "../../../../src/api";
import { BriefAdvanced } from "../../../../src/toolpages/comms/brief/BriefAdvanced";

const extra = {
  log_path: "tools/brief/.state/events.jsonl",
  hook_log: "tools/brief/.state/hook.log",
  hook_tail: [],
  deliveries: {},
  away: {},
};
const health = (wired: boolean): ToolHealth => ({
  id: "brief",
  name: "Brief",
  group: "",
  platform: "windows",
  supportedHere: true,
  setupStatus: "done",
  state: "active",
  words: "installed",
  fix: "",
  command: "",
  wired,
  active: true,
});

describe("BriefAdvanced", () => {
  it.each([
    ["added", health(true), "UserPromptSubmit · added to Claude Code · log"],
    ["not added", health(false), "UserPromptSubmit · not added to Claude Code · log"],
    ["not read yet", null, "UserPromptSubmit · log"],
  ])("the prompt hook row says whether it is added: %s", (_name, status, words) => {
    const html = renderToStaticMarkup(<BriefAdvanced data={{ extra, settings: [], status }} />);
    expect(html).toContain(words);
    if (!status) expect(html).not.toContain("Claude Code");
  });
});
