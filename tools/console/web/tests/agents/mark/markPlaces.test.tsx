// Every place that shows an agent's name and state shows the mark too, and a room's name is
// escaped and kept off our own sentences.
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { AgentHead, ApprovalList } from "../../../src/agents";
import { AgentRow } from "../../../src/agents/tree/AgentRow";
import type { AgentNode, Question, RoomMark } from "../../../src/api";
import { QuestionDialog } from "../../../src/questions/dialog/QuestionDialog";
import { initialState } from "../../../src/state";
import type { AppState } from "../../../src/state";
import { SessionsView } from "../../../src/toolpages/agents/sessions/SessionsView";
import { mainTree } from "../../state/serverFixture";

const store = vi.hoisted(() => ({ state: null as unknown }));
vi.mock("../../../src/state", async (original) => ({
  ...(await original<object>()),
  useStore: () => ({ state: store.state, dispatch: () => {} }),
}));
const HOSTILE = "<img src=x onerror=alert(1)> is safe";
// The real hook reads after mounting, which a static render never does.
vi.mock("../../../src/agents/mark/useRoomName", () => ({
  useRoomName: () => ({ state: "found", name: HOSTILE }),
}));

const UNSURE: RoomMark = { state: "unsure" };
const UNSURE_WORDS = "! Marked, or Signal can't tell";
const CARD_WORDS = "! Answer this here or on the phone.";
const BASE = mainTree().main as AgentNode;
const manager = (mark: RoomMark): AgentNode => ({
  ...BASE,
  id: "m1",
  role: "manager",
  name: "Weekly plan",
  state: "working",
  mark,
});

/** `node` rendered over a store whose tree is this main and manager, m1 shown unless `target` is null. */
function render(node: ReactNode, main: RoomMark, mark: RoomMark, target: string | null = "m1") {
  const agents = {
    ...initialState.agents,
    tree: { main: { ...BASE, mark: main }, managers: [manager(mark)] },
    target,
    approvals: [{ id: "a1", agent: "m1", tool: "Bash", description: "", repo: "", at: 0 }],
  };
  store.state = { ...initialState, agents } satisfies AppState;
  return renderToStaticMarkup(node).replaceAll("&#x27;", "'");
}

const QUESTION: Question = {
  id: "q1",
  agent: "m1",
  asker: "Weekly plan",
  route: "console",
  repo: "Signal",
  room: null,
  at: 0,
  questions: [
    { question: "Ship?", header: "", options: [], multiSelect: false, recommended: null },
  ],
};
const ROOM = { id: "c0de", name: "Ops", ask: "a1", note: "", askerId: "", askerKey: "" };
const dialog = (question: Question) => (
  <QuestionDialog
    question={question}
    total={1}
    isOpen
    isStale={false}
    isPhone={false}
    now={0}
    agentName="Weekly plan"
    onShowAgent={() => {}}
  />
);
/** SessionsView takes the app state as a prop, so it is read after the store is set. */
function Sessions() {
  const data = { app: store.state as AppState, read: {} };
  return <SessionsView data={data} state={{ empty: null } as never} />;
}
const row = (mark: RoomMark) => (
  <AgentRow node={manager(mark)} isSelected={false} now={0} onPick={() => {}} />
);

describe("the mark, wherever an agent is shown", () => {
  const unmarked: RoomMark = { state: "unmarked" };

  it.each<[string, (mark: RoomMark) => string, string]>([
    ["a tree row", (mark) => render(row(mark), unmarked, mark), UNSURE_WORDS],
    ["a manager's head", (mark) => render(<AgentHead />, unmarked, mark), UNSURE_WORDS],
    ["main's head", (mark) => render(<AgentHead />, mark, unmarked, null), UNSURE_WORDS],
    ["a manager's task row", (mark) => render(<Sessions />, unmarked, mark), UNSURE_WORDS],
    ["main's task row", (mark) => render(<Sessions />, mark, unmarked), UNSURE_WORDS],
    ["an approval card", (mark) => render(<ApprovalList />, unmarked, mark), CARD_WORDS],
    ["a question card", (mark) => render(dialog(QUESTION), unmarked, mark), CARD_WORDS],
  ])("%s says so for an unsure agent and nothing for an unmarked one", (_name, draw, words) => {
    expect(draw(UNSURE)).toContain(words);
    expect(draw(unmarked)).not.toContain(words);
  });

  it("keeps a question's note in the sticky foot, above Answer", () => {
    const html = render(dialog(QUESTION), unmarked, UNSURE);
    expect(html).toMatch(/<div class="[^"]*foot[^"]*"><p[^>]*>! Answer this here.*?>Answer</);
  });

  it("leaves a room's own question to its notice", () => {
    const html = render(dialog({ ...QUESTION, room: ROOM }), unmarked, UNSURE);
    expect(html).not.toContain(CARD_WORDS);
  });

  it("escapes a room's name and keeps it off our sentences", () => {
    const mark: RoomMark = {
      state: "marked",
      cause: "agent",
      room: "7f3a".repeat(16),
      via: "gone-1",
      at: null,
    };
    const html = render(<AgentHead />, mark, unmarked, null);
    expect(html).not.toContain("<img");
    expect(html).toMatch(/<dd>key 7f3a7f3a <bdi[^>]*>[^<]*is safe<\/bdi><\/dd>/);
    const sentences = html.match(/<p[^>]*>.*?<\/p>/g) ?? [];
    expect(sentences.join("")).not.toContain("is safe");
    for (const words of [
      "This agent has been given text from a room.",
      "not known",
      "gone-1 (no longer listed)",
      "Every manager Main starts gets the mark too.",
    ])
      expect(html).toContain(words);
  });
});
