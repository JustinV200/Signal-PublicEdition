// The composer with no props is Home's; with a room's target it takes the
// room's words and leaves Home's input id alone.
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { Composer } from "../../../../src/shell/home/composer";
import type { CommandSource, ComposerTarget } from "../../../../src/shell/home/composer";
import { boxFor } from "../../../../src/shell/home/composer/draft/boxStore";
import { SendFailure } from "../../../../src/shell/home/composer/send/SendFailure";
import { WhichSkill } from "../../../../src/shell/home/composer/send/WhichSkill";
import { StoreProvider } from "../../../../src/state";
import { ROWS } from "./fixture";

const room: ComposerTarget = {
  name: "Website project",
  placeholder: "Message Website project…",
  isWorking: true,
  offReason: null,
  draftKey: "website:chat",
  send: () => ({ kind: "sent" }),
};
const commands: CommandSource = {
  status: "ready",
  error: null,
  reload: () => {},
  groups: () => [],
  models: { names: [], current: null },
  pickedLine: () => null,
  choicesFor: () => [],
};

const render = (node: ReactNode) =>
  renderToStaticMarkup(<StoreProvider loginKey={null}>{node}</StoreProvider>);

describe("Composer", () => {
  it("with no props it is Home's composer", () => {
    const html = render(<Composer />);
    expect(html).toContain("Message Main…");
    expect(html).toContain('id="console-input"');
    expect(html).not.toContain("Stop &amp; send");
  });

  it("Home's box comes back with its text and picked skill after leaving Home", () => {
    render(<Composer />);
    const picked = { row: ROWS[9], line: "Runs code-review from repo" };
    boxFor("home").set({ draft: "/code-review half typed", picked });
    const back = render(<Composer />);
    expect(back).toContain(">/code-review half typed</textarea>");
    expect(back).toContain("Runs code-review from repo");
    boxFor("home").set({ draft: "", picked: null });
  });

  it("a room target sets the words and Stop & send, without Home's input id", () => {
    const html = render(<Composer target={room} commands={commands} />);
    expect(html).toContain('placeholder="Message Website project…"');
    expect(html).toContain('aria-label="message to Website project"');
    expect(html).toContain("Stop &amp; send");
    expect(html).not.toContain("console-input");
  });

  it("an off room shows why, and Send is off", () => {
    const off = { ...room, offReason: "No member is reachable" };
    const html = render(<Composer target={off} commands={commands} />);
    const reasonId = /<p id="([^"]+)"[^>]*>No member is reachable<\/p>/.exec(html)?.[1];
    expect(html).toContain(`aria-describedby="${reasonId}"`);
    // Stop & send and Send: greyed but focusable, each described by the reason.
    expect(
      html.split('aria-disabled="true" aria-description="No member is reachable"'),
    ).toHaveLength(3);
    expect(html).toContain("<textarea");
    expect(html).not.toMatch(/<textarea[^>]*disabled/);
  });

  it("a pending room box names its status line, and Home has none", () => {
    const sending = { ...room, draftKey: "website:sending" };
    boxFor(sending.draftKey).set({ draft: "hi", pending: true });
    const html = render(<Composer target={sending} commands={commands} />);
    const statusId = /<span id="([^"]+)" role="status"[^>]*>Sending…</.exec(html)?.[1];
    expect(html).toContain(`aria-describedby="${statusId}"`);
    const home = render(<Composer />);
    expect(home).not.toContain('role="status"');
    expect(home).not.toContain("aria-describedby");
  });

  it("WhichSkill names both choices", () => {
    const choices = ["Room skill", "Your skill"].map((label) => ({ label, row: ROWS[0] }));
    const html = render(<WhichSkill name="deploy" choices={choices} onChoose={() => {}} />);
    expect(html).toContain('aria-label="Which /deploy?"');
    expect(html).toContain(">Room skill</button>");
    expect(html).toContain(">Your skill</button>");
  });

  it("SendFailure says why and offers Retry", () => {
    const html = render(<SendFailure words="offline" onRetry={() => {}} />);
    expect(html).toContain('role="alert"');
    expect(html).toContain("Not sent: offline");
    expect(html).toContain(">Retry</button>");
  });
});
