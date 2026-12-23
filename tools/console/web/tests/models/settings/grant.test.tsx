// The questions that give an abliterated model something: focus starts on the safe answer.
import type { ReactElement } from "react";
import { describe, expect, it, vi } from "vitest";
import { GrantQuestion } from "../../../src/models/settings/GrantQuestion";

const seen = vi.hoisted(() => ({
  refs: [] as { current: unknown }[],
  effects: [] as (() => unknown)[],
}));
vi.mock("react", async (original) => ({
  ...(await original<Record<string, unknown>>()),
  useState: (first: unknown) => [first, () => {}],
  useEffect: (effect: () => unknown) => void seen.effects.push(effect),
  useRef: (first: unknown) => {
    const ref = { current: first };
    seen.refs.push(ref);
    return ref;
  },
}));

/** The element that was given `ref`. */
function holderOf(node: unknown, ref: object): ReactElement<Record<string, unknown>> | null {
  if (Array.isArray(node)) return node.map((child) => holderOf(child, ref)).find(Boolean) ?? null;
  const element = node as ReactElement<Record<string, unknown>> | null;
  if (!element?.props) return null;
  return element.props.ref === ref ? element : holderOf(element.props.children, ref);
}

describe("opt-in question", () => {
  it("opt-in focuses Cancel", () => {
    const tree = GrantQuestion({
      title: "Allow?",
      yes: "Yes",
      no: "Cancel",
      onYes: () => {},
      onNo: () => {},
    });

    const focused = holderOf(tree, seen.refs[0]);

    expect((focused?.props.children as ReactElement<{ children: string }>).props.children).toBe(
      "Cancel",
    );
  });

  it("answers no on Escape, but not from a box being typed in", () => {
    const onNo = vi.fn();
    const tree = GrantQuestion({
      title: "Allow?",
      yes: "Yes",
      no: "Cancel",
      onYes: () => {},
      onNo,
    });
    const escapeFrom = (tagName: string) =>
      (tree.props as { onKeyDown: (event: object) => void }).onKeyDown({
        key: "Escape",
        target: { tagName },
        preventDefault: () => {},
        stopPropagation: () => {},
      });

    escapeFrom("INPUT");
    expect(onNo).not.toHaveBeenCalled();
    escapeFrom("BUTTON");
    expect(onNo).toHaveBeenCalledOnce();
  });

  it("leaves focus alone when the person has moved elsewhere", () => {
    const presses = [true, false].map((isHere) => {
      seen.refs.length = seen.effects.length = 0;
      GrantQuestion({
        title: "Allow?",
        yes: "Yes",
        no: "Cancel",
        mayTakeFocus: () => isHere,
        onYes: () => {},
        onNo: () => {},
      });
      const focus = vi.fn();
      seen.refs[0].current = { querySelector: () => ({ focus }) };
      const stop = seen.effects[0]() as () => void;
      stop();
      return focus.mock.calls.length;
    });

    expect(presses).toEqual([1, 0]);
  });
});
