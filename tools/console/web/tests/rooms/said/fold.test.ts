// Folding a long text again keeps the reader at the button they pressed (U42 plan 4.6).
import { describe, expect, it, vi } from "vitest";
import { useShowAfterFold } from "../../../src/rooms/said/FoldButton";
import { mountHook } from "../thread/fakeReact";

vi.mock("react", () => import("../thread/fakeReact"));

describe("useShowAfterFold", () => {
  it("brings the button into view after folding, and only then", () => {
    let isOpen = false;
    const render = mountHook(() => useShowAfterFold(isOpen));
    const scrollIntoView = vi.fn();
    render().current = { scrollIntoView } as unknown as HTMLDivElement;
    isOpen = true;
    render();
    expect(scrollIntoView).not.toHaveBeenCalled();
    isOpen = false;
    render();
    expect(scrollIntoView).toHaveBeenCalledExactlyOnceWith({ block: "nearest" });
  });
});
