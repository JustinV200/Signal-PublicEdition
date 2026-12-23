// A page's settings layout: rows into sections in layout order, More split, the rows the
// layout does not name, and a key missing from its file taking its default.
import { describe, expect, it } from "vitest";
import type { PageSettingRow } from "../../../src/api";
import { fileTitle } from "../../../src/toolpages/frame/side/fileGroups";
import { placeRows, withSavedDefault } from "../../../src/toolpages/frame/side/layout/placeRows";
import type { SettingsLayout } from "../../../src/toolpages/frame/side/layout/types";

const row = (id: string, level: "basic" | "advanced", value: unknown = 1): PageSettingRow => ({
  id,
  group: "",
  value,
  type: "int",
  level,
  description: id,
  hint: "",
  min: null,
  max: null,
  choices: null,
  choicesFrom: null,
  emptyLabel: "",
  unit: "",
  isPlaceholder: false,
  recommended: null,
  isModel: false,
  file: "a.toml",
  default: 5,
});

const SLIDER = { kind: "slider", min: 0, max: 10, step: 1, format: String } as const;
const LAYOUT: SettingsLayout = {
  intro: "",
  sections: [
    { id: "one", title: "One", fields: [{ id: "b" }, { id: "a", isMore: true, control: SLIDER }] },
    { id: "empty", title: "Empty", fields: [{ id: "gone" }] },
    { id: "link", title: "Link", fields: [], Extra: () => null },
  ],
};

describe("placeRows", () => {
  it("keeps layout order, splits More, and sends the unnamed rows to other", () => {
    const rows = [row("a", "advanced"), row("x", "basic"), row("b", "basic"), row("y", "advanced")];
    const placed = placeRows(rows, LAYOUT);
    expect(placed.sections.map((s) => s.section.id)).toEqual(["one", "link"]);
    expect(placed.sections[0].shown.map((r) => r.id)).toEqual(["b"]);
    expect(placed.sections[0].more.map((r) => r.id)).toEqual(["a"]);
    expect(placed.other.map((r) => r.id)).toEqual(["x", "y"]);
    expect(placed.controls.get("a")).toBe(SLIDER);
  });

  it("gives a key missing from its file its default and keeps a set value", () => {
    expect(withSavedDefault(row("m", "basic", null)).value).toBe(5);
    expect(withSavedDefault(row("m", "basic", 7)).value).toBe(7);
  });
});

it.each([
  ["tools/calendar/schedule/schedule.psd1", "Schedule"],
  ["life/areas/job-search/runbook.md", "Runbook"],
  ["mail-digest.json", "Mail digest"],
  ["a\\b\\config.toml", "Config"],
])("fileTitle: %s", (path, expected) => {
  expect(fileTitle(path)).toBe(expected);
});
