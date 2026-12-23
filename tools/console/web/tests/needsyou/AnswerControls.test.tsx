// Each ask type's controls, and that a wait's text renders as text with its tag by the controls.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { Ask, NeedItem } from "../../src/api";
import { AnswerControls } from "../../src/needsyou/answer/AnswerControls";
import { NeedRow } from "../../src/needsyou/NeedRow";
import { StoreProvider } from "../../src/state";

const noop = () => {};
const render = (ask: Ask | null) =>
  renderToStaticMarkup(
    <AnswerControls
      refName="W1"
      about="one"
      ask={ask}
      isPending={false}
      onAnswer={noop}
      onDone={noop}
    />,
  );
const ask = (type: Ask["type"], extra: Partial<Ask> = {}): Ask => ({
  type,
  options: [],
  canDecline: false,
  ...extra,
});
const choice = (n: number): Ask =>
  ask("choice", { options: Array.from({ length: n }, (_, i) => `Option${i + 1}`) });

describe("AnswerControls", () => {
  it.each([
    ["yes_no", ask("yes_no"), [">Yes<", ">No<"]],
    ["3 choices", choice(3), [">Option1<", ">Option3<"]],
    ["6 choices", choice(6), ["<select", ">Pick<", "answer to W1"]],
    ["text", ask("text"), ["<input", ">Your answer<", "answer to W1"]],
    ["long text", ask("long_text"), ["<textarea", "Shift+Enter for a new line"]],
    ["date", ask("date"), ['type="date"', ">Your date<"]],
    [
      "yes_no that can decline",
      ask("yes_no", { canDecline: true }),
      [">Yes<", ">Decline to answer<"],
    ],
    ["done", ask("done"), [">Mark done<"]],
    ["no ask", null, [">Done<"]],
  ])("%s", (_name, ask, parts) => {
    const html = render(ask);
    parts.forEach((part) => expect(html).toContain(part));
  });
});

describe("NeedRow", () => {
  it("shows markup as text and the outside tag beside the controls", () => {
    const item: NeedItem = {
      seq: 1,
      ref: "W7",
      at: null,
      title: "Reply to <b>Dana</b>?",
      detail: "",
      priority: "high",
      source: "mail-digest",
      isUntrusted: true,
      ask: ask("yes_no"),
      logger: "",
    };
    const html = renderToStaticMarkup(
      <StoreProvider loginKey={null}>
        <NeedRow
          item={item}
          now={0}
          isSelected={false}
          onToggle={noop}
          onAnswered={noop}
          onClosed={noop}
        />
      </StoreProvider>,
    );
    expect(html).toContain("&lt;b&gt;Dana&lt;/b&gt;");
    expect(html).not.toContain("<b>");
    expect(html.indexOf("outside text")).toBeLessThan(html.indexOf(">Yes<"));
    expect(html.indexOf("outside text")).toBeGreaterThan(html.indexOf("from mail-digest"));
  });
});
