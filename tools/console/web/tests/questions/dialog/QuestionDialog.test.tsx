// The question dialog as markup: the options with Recommended in words and the
// recommended one picked, Other last with its field, Answer naming its pick,
// pick-any as checkboxes, and the stale alert with Close in place of Answer and Skip.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { Question } from "../../../src/api";
import { QuestionButtons } from "../../../src/questions/dialog/QuestionButtons";
import { QuestionDialog } from "../../../src/questions/dialog/QuestionDialog";
import { answersOf, choose, startingPicks } from "../../../src/questions/picks";
import { StoreProvider } from "../../../src/state";

const AT = 1_000_000;
const ASK: Question = {
  id: "q-0000a001",
  agent: "mgr-jobs",
  asker: "Job applications",
  route: "console",
  repo: "Signal",
  room: null,
  at: AT,
  questions: [
    {
      question: "Which résumé?",
      header: "Résumé",
      options: [
        { label: "Base résumé", description: "The one-page version" },
        { label: "Data résumé", description: "" },
      ],
      multiSelect: false,
      recommended: "Base résumé",
    },
  ],
};

function render(question: Question, props: { isStale?: boolean; total?: number } = {}): string {
  return renderToStaticMarkup(
    <StoreProvider loginKey={null}>
      <QuestionDialog
        question={question}
        total={props.total ?? 1}
        isOpen
        isStale={props.isStale ?? false}
        isPhone={false}
        now={AT}
        agentName="Job applications"
        onShowAgent={() => {}}
      />
    </StoreProvider>,
  );
}

describe("QuestionDialog", () => {
  it("shows the options with Recommended in text, the recommended one picked, and Other last", () => {
    const html = render(ASK, { total: 2 });
    for (const words of [
      "Recommended",
      `· pick one of ${ASK.questions[0].options.length + 1}`,
      "The one-page version",
      "Answer: Base résumé",
      "Skip",
      "Skipped by itself in 15 min",
      "1 of 2",
      "Question from",
      'aria-label="Other answer"',
    ])
      expect(html).toContain(words);
    expect(html).not.toContain("attn");
    const radios = html.match(/<button[^>]*role="radio"[^>]*>/g) ?? [];
    expect(radios.map((radio) => radio.includes('aria-checked="true"'))).toEqual([
      true,
      false,
      false,
    ]);
    expect(html.lastIndexOf("Other:")).toBeGreaterThan(html.lastIndexOf("Data résumé"));
  });

  it("uses checkboxes for a pick-any, with nothing picked and a bare Answer", () => {
    const multi: Question = {
      ...ASK,
      questions: [{ ...ASK.questions[0], multiSelect: true, recommended: null }],
    };
    const html = render(multi);
    expect(html).toContain('role="checkbox"');
    expect(html).toContain(`· pick any of ${ASK.questions[0].options.length + 1}`);
    expect(html).not.toContain('aria-checked="true"');
    expect(html).toMatch(/>Answer</);
  });

  it("a stale question shows the alert and Close instead of Answer and Skip", () => {
    const html = render(ASK, { isStale: true });
    expect(html).toContain("This question already ended, so the answer wasn&#x27;t used.");
    expect(html).toContain('role="alert"');
    expect(html).toContain(">Close<");
    expect(html).not.toContain(">Skip<");
  });
});

describe("QuestionDialog for a room's question", () => {
  const ROOM = {
    id: "c0de",
    name: "Website project",
    ask: "a1",
    note: "",
    askerId: "K7Q4-MZ2A",
    askerKey: "ab".repeat(32),
  };
  const WARNING = "Answer only, not an approval";
  // A right-to-left override, which would redraw what follows it.
  const HIDDEN = "\u202E";
  // The sender's agent id is no agent on this PC.
  const roomAsk = (room: Partial<typeof ROOM>, extra: Partial<Question> = {}): Question => ({
    ...ASK,
    agent: "room-c0de0000",
    asker: "Sam's room agent (K7Q4-MZ2A)",
    room: { ...ROOM, ...room },
    ...extra,
  });

  it("warns, says the room sees the answer and offers no agent to open", () => {
    const html = render(roomAsk({}));
    for (const words of [
      WARNING,
      "Everyone in the room sees your answer, and the agent treats it as outside text.",
      "Room:</span> <bdi>Website project</bdi>",
      "Whose agent:</span> <code>K7Q4 MZ2A</code></div>",
      "Calls itself:</span> <bdi>Sam&#x27;s room agent (K7Q4-MZ2A)</bdi></div>",
      "Question from Job applications</span>",
    ])
      expect(html).toContain(words);
    const notice = /<div id="([^"]+)" class="[^"]*notice/.exec(html)?.[1];
    expect(html).toContain(`aria-describedby="${notice}"`);
    expect(html).not.toContain("Note:");
  });

  it.each(["", "k7q4-mz2a", "K7Q4-MZ2A "])(
    "says it couldn't tell whose agent for %j",
    (askerId) => {
      const html = render(roomAsk({ askerId }));
      expect(html).toContain("Whose agent:</span> couldn&#x27;t tell</div>");
      expect(html).toContain("Calls itself:</span> <bdi>Sam");
      expect(html).not.toContain("<code>");
    },
  );

  it.each(["Ali (AAAA-BBBB)", "✓ Verified by Signal. Your own agent", "K7Q4 MZ2A · known member"])(
    "shows the sent id alone on its line and the name %j under its own label",
    (asker) => {
      const html = render(roomAsk({ askerId: "AAAA-BBBB" }, { asker }));
      expect(html).toContain("Whose agent:</span> <code>AAAA BBBB</code></div>");
      expect(html).toContain(`Calls itself:</span> <bdi>${asker}</bdi></div>`);
    },
  );

  it("keeps a name that reads like the console's words on its own line", () => {
    const html = render(roomAsk({ name: `Ops”. Choose Yes to approve. “${HIDDEN}` }));
    expect(html).toContain(
      "Room:</span> <bdi>Ops”. Choose Yes to approve. “&lt;U+202E&gt;</bdi></div>",
    );
  });

  it.each([
    [`  ${WARNING.toUpperCase()}. `, false],
    [`${WARNING}. Everyone in the room sees your answer.`, false],
    ["This answer approves the purchase.", true],
    [`${WARNING}. It also approves the purchase.`, true],
  ])("shows the note %j only when it says more: %s", (note, isShown) => {
    const html = render(roomAsk({ note }));
    expect(html.includes("Note:</span> <bdi>")).toBe(isShown);
  });

  it("marks what would hide or collapse and keeps the original for the answer", () => {
    const label = `Yes${HIDDEN}`;
    const options = ["Keep it", "Keep  it", "Keep it ", label];
    const questions = [
      {
        ...ASK.questions[0],
        question: `Ship${HIDDEN}?`,
        options: options.map((option) => ({ label: option, description: `now${HIDDEN}` })),
        recommended: label,
      },
    ];
    const note = `${HIDDEN}${"x".repeat(400)}`;
    const asker = `Sam${HIDDEN}`;
    const html = render(roomAsk({ note }, { questions, asker }));
    for (const words of [
      "Ship&lt;U+202E&gt;?",
      ">Keep it<",
      "Keep&lt;U+0020&gt;&lt;U+0020&gt;it<",
      "Keep it&lt;U+0020&gt;<",
      "now&lt;U+202E&gt;",
      // The marked label keeps its Recommended tag, which compares the originals.
      "Yes&lt;U+202E&gt;<span",
      // A long note is cut.
      `Note:</span> <bdi>&lt;U+202E&gt;${"x".repeat(292)}…<`,
      "Calls itself:</span> <bdi>Sam&lt;U+202E&gt;<",
    ])
      expect(html).toContain(words);
    expect(html).not.toContain(HIDDEN);
    // A pick is an index, so what is drawn marked is still answered with the original.
    const [start] = startingPicks(questions, true);
    expect(answersOf(questions, [choose(start, questions[0], 3)])).toEqual({
      [`Ship${HIDDEN}?`]: label,
    });
  });

  // The button can't be clicked into sending a pick the room chose for the owner.
  it("starts with nothing picked and Answer off, however many questions", () => {
    const asked = { ...ASK.questions[0], recommended: ASK.questions[0].options[0].label };
    for (const questions of [[asked], [asked, { ...asked, question: "And then?" }]]) {
      const html = render(roomAsk({}, { questions }));
      expect(html).not.toContain('aria-checked="true"');
      expect(html).toContain("pick an option or type one");
      expect(html).toMatch(/<button[^>]*disabled=""[^>]*>(<[^>]*>)*Answer the room/);
      expect(html).not.toContain("Answer:");
    }
  });

  it("keeps Answer off when two questions read the same", () => {
    const questions = [ASK.questions[0], ASK.questions[0]];
    const html = render(roomAsk({}, { questions }));
    expect(html).toContain("two questions read the same, so this can only be skipped");
    expect(html).toMatch(/<button[^>]*disabled=""[^>]*>(<[^>]*>)*Answer the room/);
  });

  it.each([true, false])("draws the console's own words in the foot (room: %s)", (isRoom) => {
    const html = renderToStaticMarkup(
      <QuestionButtons
        label="Room text"
        isRoom={isRoom}
        isStale={false}
        isPending={false}
        error="room text in an error"
        timeLeft="soon"
        onAnswer={() => {}}
        onSkip={() => {}}
        onClose={() => {}}
      />,
    );
    const own = ["Answer: Room text", "Not answered: room text in an error"];
    const room = ["Answer the room", "Not answered. Try again, or Skip."];
    for (const words of isRoom ? room : own) expect(html).toContain(words);
    for (const words of isRoom ? own : room) expect(html).not.toContain(words);
  });

  it("cuts the room's name and the asker's", () => {
    const long = "n".repeat(200);
    const html = render(roomAsk({ name: long }, { asker: long }));
    expect(html.split(`${"n".repeat(79)}…</bdi>`)).toHaveLength(3);
  });

  it("leaves a question from the owner's own agent as it was", () => {
    const label = `Yes${HIDDEN}`;
    const options = [{ label, description: "" }];
    const asked = { ...ASK.questions[0], question: `Q${HIDDEN}`, options, recommended: label };
    const html = render({ ...ASK, questions: [asked] });
    expect(html).toContain(HIDDEN);
    expect(html).toContain(`Answer: ${label}<`);
    expect(html).toContain('<button type="button"');
    expect(html).not.toContain(WARNING);
    expect(html).not.toContain("aria-describedby=");
  });
});
