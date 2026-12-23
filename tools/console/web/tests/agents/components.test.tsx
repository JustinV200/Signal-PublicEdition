// The shared agent components as markup: a reply mid-stream shows its text
// growing with `writing…`, a reply cut off says `(interrupted)` in words, and
// an approval card names the agent, the tool and what it wants, with Allow
// and Deny, and the head offers no Start before the first tree arrives.
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { AgentHead, ApprovalCard } from "../../src/agents";
import { AgentRow } from "../../src/agents/tree/AgentRow";
import type { AgentNode } from "../../src/api";
import { mainTree } from "../state/serverFixture";
import { toolWords } from "../../src/agents/approval/toolWords";
import { LiveReply } from "../../src/agents/LiveReplies";
import { StoreProvider } from "../../src/state";
import { MessageRow } from "../../src/messages/MessageRow";

/** Renders inside a store, since the card's controls use it. */
function render(node: ReactNode): string {
  return renderToStaticMarkup(<StoreProvider loginKey={null}>{node}</StoreProvider>);
}

describe("agent components", () => {
  it("shows a reply growing, then a cut-off one marked (interrupted)", () => {
    const live = renderToStaticMarkup(<LiveReply who="Main" text="Half a **reply**" />);
    expect(live).toContain("writing…");
    expect(live).toContain("<strong>reply</strong>");

    const cut = renderToStaticMarkup(
      <MessageRow
        message={{ id: "m", role: "claude", kind: "chat", text: "Half", at: 0, interrupted: true }}
        agentName="Main"
        live={false}
        onRetry={() => {}}
      />,
    );
    expect(cut).toContain(">Main</span>");
    expect(cut).toContain("Half");
    expect(cut).toContain("(interrupted)");
  });

  it("asks for Allow or Deny, naming the agent, the tool and what for", () => {
    const html = render(
      <ApprovalCard
        agentName="Job apps"
        approval={{
          id: "a-0000beef",
          agent: "mgr-1",
          tool: "mcp__mail__send",
          description: "Send the follow-up email",
          repo: "Signal",
          at: 0,
        }}
      />,
    );
    for (const words of [
      "Job apps",
      "Mail: send",
      "Working in",
      "Send the follow-up email",
      "needs your OK",
    ])
      expect(html).toContain(words);
    expect(html).toMatch(/>Allow</);
    expect(html).toMatch(/>Deny</);
    expect(html).not.toContain(">mcp__mail__send<"); // the exact name is only the tooltip
  });

  it.each([
    ["mcp__mail__send", "Mail: send"],
    ["mcp__analysis-chamber__chamber_start", "Analysis chamber: chamber start"],
    ["Bash", "Bash"],
  ])("toolWords: %s", (tool, expected) => {
    expect(toolWords(tool)).toBe(expected);
  });

  it("draws unread and inactive in words, subagent buttons only on request", () => {
    vi.stubGlobal("localStorage", { getItem: () => '["m1"]' });
    const sub = {
      id: "s1",
      kind: "Explore",
      description: "Find it",
      state: "running",
      progress: "",
      model: null,
      modelLabel: null,
    };
    const manager = {
      ...(mainTree().main as AgentNode),
      id: "m1",
      role: "manager" as const,
      name: "Weekly plan",
      activity: "inactive" as const,
      idleSince: "2026-12-20 09:12:00",
      unread: 2,
      subagents: [sub],
    };
    const row = (node: AgentNode, onOpenSubagent?: () => void) =>
      renderToStaticMarkup(
        <AgentRow
          node={node}
          isSelected={false}
          now={Date.parse("2026-12-20T15:00:00")}
          onPick={() => {}}
          renderActions={() => <b>Pin Close</b>}
          onOpenSubagent={onOpenSubagent}
        />,
      );
    const plain = row(manager);
    expect(plain).toContain('aria-label="2 new messages"');
    expect(plain).toContain("2 new");
    expect(plain).toContain("inactive · idle since today 09:12");
    expect(plain).toContain("Pin Close");
    expect(plain).not.toContain("transcript)");
    expect(row({ ...manager, unread: 1 })).toContain('aria-label="1 new message"');
    expect(row(manager, () => {})).toContain('aria-label="Read Find it (read-only transcript)"');
    expect(row({ ...manager, role: "main" })).toContain("Pin Close"); // Main has its model button.
    vi.unstubAllGlobals();
  });

  it("shows main's state as unknown, with no Start, before the first tree", () => {
    const html = render(<AgentHead />);
    expect(html).toContain("unknown");
    expect(html).not.toMatch(/>Start</);
  });
});
