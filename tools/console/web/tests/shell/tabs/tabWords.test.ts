// Home's tab words count open questions only: one past the daemon's timeout (930 s hide) drops out.
import { describe, expect, it } from "vitest";
import type { AgentNode } from "../../../src/api";
import { parseServerEvent } from "../../../src/api/parse";
import { mainTree } from "../../state/serverFixture";
import { initialState, reduce } from "../../../src/state";
import { homeNeedsYouWords, homeTabWords } from "../../../src/shell/tabs/tabWords";

const NOW = Date.parse("2026-12-15T14:30:00.000+00:00");
const MINUTE = 60_000;

function ask(minutesAgo: number) {
  const data = {
    id: "q-1",
    agent: "mgr-1",
    at: new Date(NOW - minutesAgo * MINUTE).toISOString(),
    questions: [{ question: "Which one?", header: "Pick" }],
  };
  const parsed = parseServerEvent("question", JSON.stringify(data));
  if (!parsed) throw new Error("unknown event question");
  return reduce(initialState, { type: "server", event: parsed, now: NOW });
}

describe("homeTabWords", () => {
  it.each([
    [1, "1 needs you"],
    [16, null],
  ])("a question %i min old gives %s", (minutesAgo, words) => {
    expect(homeTabWords(ask(minutesAgo), NOW)).toBe(words);
    // The needs-you words alone are what stays on screen under 720px (NU-02).
    expect(homeNeedsYouWords(ask(minutesAgo), NOW)).toBe(words);
  });
});

describe("the tree's unread messages", () => {
  it("make Home read `N new`, summed over main and the managers, until something needs you", () => {
    const main = mainTree({ unread: 1 });
    const mgr = { ...(main.main as AgentNode), id: "m1", role: "manager" as const, unread: 2 };
    const tree = { main: main.main, managers: [mgr] };
    const state = reduce(initialState, {
      type: "server",
      event: { type: "tree", data: tree },
      now: NOW,
    });
    expect(homeTabWords(state, NOW)).toBe("3 new");
    expect(homeTabWords(state, NOW, 1)).toBe("1 needs you");
  });
});

describe("the brief's waits", () => {
  it("add to Home's count on their own and with a question", () => {
    expect(homeNeedsYouWords(initialState, NOW, 1)).toBe("1 needs you");
    expect(homeTabWords(ask(1), NOW, 2)).toBe("3 need you");
  });
});
