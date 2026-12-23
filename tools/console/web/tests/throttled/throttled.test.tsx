// Throttled mode's switch: what each state shows, and that a failed save loses no chosen number.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { AgentNode, ThrottledChange, ThrottledMode } from "../../src/api";
import { StoreProvider } from "../../src/state";
import { ThrottledControl } from "../../src/throttled";
import { ThrottledSaver } from "../../src/throttled/saver";
import type { SaverView } from "../../src/throttled/saver";
import { ThrottledPanel } from "../../src/throttled/ThrottledControl";
import { mainTree } from "../state/serverFixture";

const ON: ThrottledMode = { on: true, agents: 2 };
const OFF: ThrottledMode = { on: false, agents: 2 };
const SETTLED: SaverView = { pending: {}, failed: null, problem: "" };
const base = mainTree().main as AgentNode;
const TREE = {
  main: base,
  managers: [true, true, false].map((waitsTurn, index) => ({
    ...base,
    id: `m${index}`,
    waitsTurn,
  })),
};

function shown(mode: ThrottledMode, saving: Partial<SaverView> = {}, isDown = false): string {
  return renderToStaticMarkup(
    <ThrottledPanel
      mode={mode}
      tree={TREE}
      saving={{ ...SETTLED, ...saving }}
      isDown={isDown}
      onChange={() => {}}
    />,
  );
}

describe("ThrottledPanel", () => {
  it.each([
    ["on", shown(ON), ["Throttled: 2 at once, 2 waiting", 'aria-checked="true"'], ["Saving"]],
    [
      "off",
      shown(OFF),
      ['aria-checked="false"', "Off: any number", "Nothing running is stopped."],
      ["Throttled:"],
    ],
    ["saving", shown(OFF, { pending: { agents: 5 } }), ["Saving…", "Agents at once: 5"], []],
    [
      "a failed number stays, and the switch shows what is real",
      shown(OFF, { failed: { on: true, agents: 7 }, problem: "no answer" }),
      ["wasn't saved: no answer", "Try again", "Agents at once: 7", 'aria-checked="false"'],
      ["Saving"],
    ],
    [
      "the daemon stopped answering",
      shown(ON, {}, true),
      ["Can't read or change it now", "last known", "disabled"],
      ["Throttled:"],
    ],
  ])("%s", (_name, html, has, hasNot) => {
    const text = html.replaceAll("&#x27;", "'");
    for (const words of has) expect(text).toContain(words);
    for (const words of hasNot) expect(text).not.toContain(words);
  });

  it("shows nothing before a daemon says it knows the mode", () => {
    const html = renderToStaticMarkup(
      <StoreProvider loginKey={null}>
        <ThrottledControl />
      </StoreProvider>,
    );
    expect(html).toBe("");
  });
});

describe("ThrottledSaver", () => {
  const calls = () => ({ onSaved: vi.fn(), onSignedOut: vi.fn() });

  it("sends presses made during a save together, after it", async () => {
    const answers: (() => void)[] = [];
    const save = vi.fn(
      (change: ThrottledChange) =>
        new Promise<ThrottledMode>((resolve) => answers.push(() => resolve({ ...OFF, ...change }))),
    );
    const saver = new ThrottledSaver(save);
    const page = calls();
    const done = saver.change({ agents: 3 }, page);
    void saver.change({ agents: 4 }, page);
    void saver.change({ on: true }, page);
    expect(saver.read().pending).toEqual({ agents: 4, on: true });
    answers[0]();
    await vi.waitFor(() => expect(answers).toHaveLength(2));
    answers[1]();
    await done;
    expect(save.mock.calls).toEqual([[{ agents: 3 }], [{ agents: 4, on: true }]]);
    expect(page.onSaved).toHaveBeenLastCalledWith({ on: true, agents: 4 });
    expect(saver.read()).toEqual(SETTLED);
  });

  it("keeps a number it couldn't save, and sends it with the next press", async () => {
    const save = vi
      .fn<(change: ThrottledChange) => Promise<ThrottledMode>>()
      .mockRejectedValueOnce(new Error("no answer"))
      .mockResolvedValueOnce({ on: true, agents: 6 });
    const saver = new ThrottledSaver(save);
    await saver.change({ agents: 6 }, calls());
    expect(saver.read()).toEqual({ pending: {}, failed: { agents: 6 }, problem: "no answer" });
    await saver.change({ on: true }, calls());
    expect(save).toHaveBeenLastCalledWith({ on: true, agents: 6 });
    expect(saver.read()).toEqual(SETTLED);
  });
});
