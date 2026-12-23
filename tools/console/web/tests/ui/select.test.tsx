// The shared Select: which options it shows (a saved value the list lacks stays), how they
// group and filter, and the native select up to 10 options against the typeahead from 11.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { Select } from "../../src/ui";
import type { SelectOption } from "../../src/ui";
import { groupOptions, matchOptions, moveActive, withCurrent } from "../../src/ui/select/options";

const OPTIONS: SelectOption[] = [
  { value: "bm_george", label: "George, male (bm_george)", group: "British" },
  { value: "bf_emma", label: "Emma, female (bf_emma)", group: "British" },
  { value: "af_heart", label: "Heart, female (af_heart)", group: "American" },
  { value: "none", label: "none" },
];

const many = (count: number): SelectOption[] =>
  Array.from({ length: count }, (_, i) => ({ value: `v${i}`, label: `Value ${i}`, group: "G" }));

describe("withCurrent", () => {
  it.each([
    ["bm_george", "listed", undefined, OPTIONS.length, "George, male (bm_george)"],
    ["bm_gone", "not installed", undefined, OPTIONS.length + 1, "bm_gone (not installed)"],
    ["", "x", undefined, OPTIONS.length + 1, "not set"],
    ["", "x", "none (signup tool off)", OPTIONS.length + 1, "none (signup tool off)"],
  ])("value %j", (value, missing, emptyLabel, count, firstLabel) => {
    const shown = withCurrent(OPTIONS, value, missing, emptyLabel);
    expect(shown).toHaveLength(count);
    expect(shown.find((option) => option.value === value)?.label).toBe(firstLabel);
    // The given options keep their order, and the list never drops one.
    expect(shown.filter((option) => OPTIONS.includes(option))).toEqual(OPTIONS);
  });
});

describe("groupOptions, matchOptions and moveActive", () => {
  it("groups in first-seen order with the ungrouped first, and filters by label or value", () => {
    expect(groupOptions(OPTIONS).map((g) => [g.group, g.options.length])).toEqual([
      ["", 1],
      ["British", 2],
      ["American", 1],
    ]);
    expect(matchOptions(OPTIONS, "  GEO ").map((o) => o.value)).toEqual(["bm_george"]);
    expect(matchOptions(OPTIONS, "af_h").map((o) => o.value)).toEqual(["af_heart"]);
    expect(matchOptions(OPTIONS, "")).toHaveLength(OPTIONS.length);
    expect(moveActive(-1, 1, 3)).toBe(0);
    expect(moveActive(2, 1, 3)).toBe(0);
    expect(moveActive(0, -1, 3)).toBe(2);
  });
});

describe("Select", () => {
  it("is a native select with optgroups for 10 options and a combobox for 11", () => {
    const small = renderToStaticMarkup(
      <Select id="s" options={many(10)} value="v1" onChange={() => {}} />,
    );
    expect(small).toContain("<select");
    expect(small).toContain("<optgroup");
    const large = renderToStaticMarkup(
      <Select id="s" options={many(11)} value="v1" onChange={() => {}} />,
    );
    expect(large).toContain('role="combobox"');
    expect(large).toContain('value="Value 1"');
  });
});
