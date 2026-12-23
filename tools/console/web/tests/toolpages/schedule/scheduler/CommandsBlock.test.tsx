// Approve sends the list as it stands to the desktop dialog and words each answer (ds7 6): the
// owner's Allow, Deny, no answer in 120 s, and an entry the scheduler's loader refused. The
// buttons each state shows are read from the server-rendered block.
import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { getCommands, setCommands } from "../../../../src/api/scheduler";
import type { CommandsReply } from "../../../../src/api/scheduler";
import { LOCKED_WORDS } from "../../../../src/toolpages/schedule/scheduler/advanced/CommandRow";
import {
  approveList,
  readSavedCommands,
  SETTER_DENY_WORDS,
} from "../../../../src/toolpages/schedule/scheduler/advanced/approveWords";
import { CommandsBlock } from "../../../../src/toolpages/schedule/scheduler/advanced/CommandsBlock";
import { parseAdvanced } from "../../../../src/toolpages/schedule/scheduler/advanced/commandsModel";

vi.mock("../../../../src/api/scheduler", () => ({
  setCommands: vi.fn(),
  getCommands: vi.fn(),
}));

const LIST = { "todo-sync": ["whiteboard", "todo", "sync"] };
const reply = (patch: Partial<CommandsReply>): CommandsReply => ({
  ok: false,
  errors: {},
  error: "",
  timedOut: false,
  ...patch,
});

describe("approving the allowed commands", () => {
  beforeEach(() => vi.mocked(setCommands).mockReset());

  it.each([
    ["allow", reply({ ok: true }), "✓ Approved and saved.", {}],
    [
      "deny",
      reply({ errors: { commands: SETTER_DENY_WORDS } }),
      "✗ Denied on the desktop: the list is unchanged.",
      {},
    ],
    [
      "a refusal before any dialog",
      reply({ errors: { commands: "Keep it to 50 commands or fewer." } }),
      "✗ Keep it to 50 commands or fewer.",
      {},
    ],
    [
      "an unknown key with no commands words",
      reply({ errors: { other: "Something else." } }),
      "✗ Not saved: Something else.",
      {},
    ],
    [
      "no answer",
      reply({ errors: { commands: "x" }, timedOut: true }),
      "✗ No answer in 120 s: the list is unchanged.",
      {},
    ],
    [
      "a refused entry",
      reply({ errors: { "commands.todo-sync": "It must start with a Signal tool CLI." } }),
      "✗ Not saved: 1 command needs fixing",
      { "todo-sync": "It must start with a Signal tool CLI." },
    ],
  ])("%s", async (_name, answer, words, rowErrors) => {
    vi.mocked(setCommands).mockResolvedValue(answer);
    const outcome = await approveList(LIST);
    expect(setCommands).toHaveBeenCalledWith(LIST);
    expect([outcome.words, outcome.rowErrors]).toEqual([words, rowErrors]);
  });

  it.each([
    ["approved", "", ["Approve this list", "Review and approve"]],
    ["not_approved", "Approve this list", ["Review and approve"]],
    ["changed", "Review and approve", ["Approve this list"]],
  ])("a %s list shows the right button", (state, shown, hidden) => {
    const initial = parseAdvanced({ commands: LIST, state, tool_clis: ["whiteboard"] })!;
    const markup = renderToStaticMarkup(<CommandsBlock initial={initial} />);
    if (shown) expect(markup).toContain(shown);
    for (const words of hidden) expect(markup).not.toContain(words);
    expect(markup).toContain("Add a command");
  });

  it("re-reads the saved list on mount and keeps the controls off until it lands", async () => {
    const fresh = { commands: { wake: ["sleepmode", "wake"] }, state: "approved" };
    vi.mocked(getCommands).mockResolvedValueOnce(fresh);
    const saved = await readSavedCommands();
    expect([saved?.state, Object.keys(saved?.commands ?? {})]).toEqual(["approved", ["wake"]]);
    vi.mocked(getCommands).mockRejectedValueOnce(new Error("down"));
    expect(await readSavedCommands()).toBeNull();
    // Before that read lands (the first paint), Add and Edit are off.
    const initial = parseAdvanced({ commands: LIST, state: "approved", tool_clis: ["mail"] })!;
    const markup = renderToStaticMarkup(<CommandsBlock initial={initial} />);
    expect(markup.split(`title="${LOCKED_WORDS}"`).length - 1).toBeGreaterThanOrEqual(3);
  });
});
