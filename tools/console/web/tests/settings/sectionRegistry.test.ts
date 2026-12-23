// The Settings section registry: page order, and a bad section skipped without blanking the page.
import { describe, expect, it, vi } from "vitest";
import { orderSections } from "../../src/settings/sectionRegistry";

const Stub = () => null;

describe("orderSections", () => {
  it("orders sections by order then id and skips bad modules", () => {
    const error = vi.spyOn(console, "error").mockImplementation(() => undefined);
    const sections = orderSections({
      "./sections/b/section.tsx": { order: 20, default: Stub },
      "./sections/a/section.tsx": { order: 20, default: Stub },
      "./sections/z/section.tsx": { order: 5, default: Stub },
      "./sections/bad/section.tsx": { default: Stub },
      "./sections/noc/section.tsx": { order: 1 },
      "./elsewhere.tsx": { order: 1, default: Stub },
    });
    expect(sections.map((section) => section.id)).toEqual(["z", "a", "b"]);
    expect(error).toHaveBeenCalledTimes(2);
    error.mockRestore();
  });
});
