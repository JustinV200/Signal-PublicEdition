// The New manager form's words: each state's line, the warning that is always there, look-alike
// repos told apart by path, and that nothing calls the new manager unmarked.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { StartForm } from "../../../../src/shell/home/start/StartForm";
import { StartStatus } from "../../../../src/shell/home/start/StartStatus";
import type { StartPhase } from "../../../../src/shell/home/start/startStore";
import { statusLine, WARNING } from "../../../../src/shell/home/start/startWords";

const form = (notice: (StartPhase & { name: "form" })["notice"]): StartPhase => ({
  name: "form",
  notice,
});

describe("New manager words", () => {
  it.each<[StartPhase, string]>([
    [{ name: "sending" }, "Working…"],
    [{ name: "checking", last: "asking" }, "Answer the window on this PC"],
    [{ name: "checking", last: "unsure" }, "Still checking whether it started"],
    [{ name: "started", agent: "s-1" }, "✓ Started."],
    [form({ end: "denied", reason: "denied" }), "You clicked Deny"],
    [form({ end: "denied", reason: "no_answer" }), "Nobody answered within 5 minutes"],
    [form({ end: "denied", reason: "no_window" }), "The window couldn't be shown"],
    [form({ end: "denied", reason: null }), "ended without an Allow"],
    [
      form({ end: "failed", error: "no git" }),
      "You allowed it, but it couldn't be started: no git",
    ],
    [form({ end: "unknown" }), "Signal has no manager from this start"],
    [form({ end: "refused", words: "unknown op" }), "Not started: unknown op"],
    [form({ end: "stopped" }), "The window may still be open on this PC"],
  ])("%j says %s", (phase, words) => {
    expect(statusLine(phase)).toContain(words);
    expect(statusLine(phase)).not.toContain("unmarked");
  });

  it.each([
    [true, false],
    [false, true],
  ])("with the manager listed: %s, Open is off: %s", (isListed, isOff) => {
    const html = renderToStaticMarkup(
      <StartStatus
        phase={{ name: "started", agent: "s-1" }}
        isListed={isListed}
        onStop={() => {}}
        onOpen={() => {}}
        onStartAnother={() => {}}
      />,
    );
    expect(html.includes("disabled")).toBe(isOff);
    expect(html.includes("in the list of agents yet, or it was closed")).toBe(isOff);
  });

  it("warns about pasting and tells same-named repos apart by path", () => {
    const html = renderToStaticMarkup(
      <StartForm
        draft={{ repo: "", prompt: "", name: "", kind: "code" }}
        phase="form"
        repos={{
          repos: [
            { name: "Signal", path: "C:\\a\\Signal" },
            { name: "Signal", path: "C:\\b\\Signal" },
          ],
          error: "",
          isReading: false,
          reread: () => {},
        }}
        onEdit={() => {}}
        onStart={() => {}}
      />,
    );
    expect(html).toContain(renderToStaticMarkup(<>! {WARNING}</>));
    expect(html).toContain("Signal (C:\\a\\Signal)");
    expect(html).toContain("Signal (C:\\b\\Signal)");
    expect(html).toContain("Pick a repo.");
  });
});
