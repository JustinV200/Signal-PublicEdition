// A part that failed always carries its own way to read again.
import type { ReactElement, ReactNode } from "react";
import { describe, expect, it, vi } from "vitest";
import type { PartView } from "../../../src/rooms/live/roomReads";
import { PartGate } from "../../../src/rooms/parts/PartGate";
import { Button } from "../../../src/ui";

/** Every button's press in the tree `PartGate` returned. */
function presses(node: ReactNode): (() => void)[] {
  if (Array.isArray(node)) return node.flatMap(presses);
  if (!node || typeof node !== "object") return [];
  const { type, props } = node as ReactElement<{ children?: ReactNode; onClick(): void }>;
  return type === Button ? [props.onClick] : presses(props.children);
}

const error = { error: "down", fix: "", command: "", code: "" };

describe("PartGate", () => {
  it.each<[string, PartView<string>]>([
    ["with data", { data: "old rows", error }],
    ["without data", { data: null, error }],
  ])("offers its own Check again %s", (_, part) => {
    const onRetry = vi.fn();
    const found = presses(PartGate({ part, what: "the files", onRetry, children: (d) => d }));
    expect(found).toHaveLength(1);
    found[0]();
    expect(onRetry).toHaveBeenCalledTimes(1);
  });
});
