// The Autostart rows: each state reads as a word, never colour alone, with the
// button that flips it, and an unknown state from the CLI reads Not set up.
import { describe, expect, it } from "vitest";
import { parseAutostart } from "../../../src/api";
import { autostartItem, toggleLabel } from "../../../src/views/setup/autostart/autostartWords";

const row = { tool: "trading-desk", name: "Trading desk", task: "Signal trading-desk daemon" };

describe("autostart rows", () => {
  it.each([
    ["on", true, "On", "starts at logon · running now", "Turn off"],
    ["off", false, "Off", "starts at logon", "Turn on"],
    ["weird", false, "Not set up", "starts at logon", "Set up and turn on"],
  ])("state %s", (state, running, label, words, button) => {
    const [task] = parseAutostart([{ ...row, trigger: "logon", state, running }]);
    const item = autostartItem(task);
    expect([item.look.label, item.words, toggleLabel(task.state)]).toEqual([label, words, button]);
  });
});
