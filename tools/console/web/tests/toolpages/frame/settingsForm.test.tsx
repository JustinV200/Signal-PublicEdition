// A settings save: the result lines in words, which typed drafts survive (a refused
// value keeps what was typed), and Save starting off with `nothing changed`.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { PageSettingRow, SettingsSaveResult } from "../../../src/api";
import { draftsAfterSave, resultLines } from "../../../src/toolpages/frame/side/saveWords";
import type { SettingsLayout } from "../../../src/toolpages/frame";
import { SettingsForm } from "../../../src/toolpages/frame/side/SettingsForm";
import { SettingsPanel } from "../../../src/toolpages/frame/side/SettingsPanel";

const RESULT: SettingsSaveResult = {
  set: ["auto_publish"],
  errors: { max_parallel_runs: "must be 1-10" },
  reruns: {},
  placeholdersLeft: ["private_root"],
  messages: [],
};
const FIELDS = new Set(["max_parallel_runs", "auto_publish"]);

const ROW: PageSettingRow = {
  id: "max_parallel_runs",
  group: "",
  value: 2,
  type: "int",
  level: "basic",
  description: "Runs that may work at once",
  hint: "",
  min: 1,
  max: 10,
  choices: null,
  choicesFrom: null,
  emptyLabel: "",
  unit: "",
  isPlaceholder: false,
  recommended: null,
  isModel: false,
  file: "config.toml",
  default: 2,
};

describe("settings save", () => {
  it("words the result and keeps a refused draft", () => {
    expect(resultLines(RESULT, FIELDS).map((line) => line.text)).toEqual([
      "Saved 1 setting.",
      "Not saved: 1 value refused",
      "Placeholders left: private_root",
    ]);
    const reran = { ...RESULT, errors: {}, reruns: { daemon: "Restart the daemon" } };
    expect(resultLines(reran, FIELDS)[0].text).toBe("Saved. Re-ran: Restart the daemon.");
    expect(draftsAfterSave({ auto_publish: "yes", max_parallel_runs: "11" }, RESULT.set)).toEqual({
      max_parallel_runs: "11",
    });
  });

  it("starts with Save off for nothing changed and the saved value in its field", () => {
    const html = renderToStaticMarkup(
      <SettingsForm tool="analysis-chamber" rows={[ROW]} onSaved={async () => {}} />,
    );
    expect(html).toContain('title="nothing changed"');
    expect(html).toContain('value="2"');
    expect(html).toContain("(1-10)");
    expect(html).toContain(">default<");
  });

  it("shows a number's unit and range after its box", () => {
    const speed: PageSettingRow = {
      ...ROW,
      id: "tts.speed",
      type: "float",
      value: 1,
      default: 1,
      min: 0.5,
      max: 2,
      unit: "times normal",
    };
    const html = renderToStaticMarkup(
      <SettingsForm tool="audiohub" rows={[speed]} onSaved={async () => {}} />,
    );
    expect(html).toContain("times normal");
    expect(html).toContain("(0.5-2)");
  });
});

describe("settings form with a page layout", () => {
  it("shows sections in order, hides More rows, and keeps an out-of-range slider value", () => {
    const slider = {
      kind: "slider",
      min: 5,
      max: 120,
      step: 5,
      format: (s: number) => `${s} s`,
    } as const;
    const layout: SettingsLayout = {
      intro: "",
      sections: [
        { id: "one", title: "First part", fields: [{ id: "wait", control: slider }] },
        {
          id: "two",
          title: "Second part",
          fields: [
            { id: "hidden", isMore: true },
            {
              id: "pick",
              control: { kind: "select", options: [{ value: "0", label: "First camera" }] },
            },
          ],
        },
      ],
    };
    const rows = [
      { ...ROW, id: "wait", description: "Wait before", type: "float" as const, value: 600 },
      { ...ROW, id: "hidden", description: "Hidden row" },
      { ...ROW, id: "pick", description: "Pick", value: 0, default: 0, min: 0, max: null },
    ];
    const html = renderToStaticMarkup(
      <SettingsForm tool="whiteboard" rows={rows} layout={layout} onSaved={async () => {}} />,
    );
    expect(html.indexOf("First part")).toBeLessThan(html.indexOf("Second part"));
    expect(html).not.toContain("Hidden row");
    expect(html).toContain("First camera");
    expect(html).not.toContain("(min 0)"); // a select shows no number-box range words
    expect(html).toContain("Show 1 more");
    expect(html).toContain("outside the slider (5 s to 120 s)");
    expect(html).toContain('title="nothing changed"');
  });
});

describe("settings panel with no settings", () => {
  it.each([
    [true, "No settings. Vault is set up and runs with its defaults."],
    [false, "No settings until Vault is set up."],
  ])("set up %s", (isSetUp, words) => {
    const part = { data: [], error: null, at: 0 };
    const html = renderToStaticMarkup(
      <SettingsPanel
        tool="vault"
        name="Vault"
        part={part}
        isSetUp={isSetUp}
        onSaved={async () => {}}
      />,
    );
    expect(html).toContain(words);
  });

  it("shows a page's own block instead of `No settings`", () => {
    const html = renderToStaticMarkup(
      <SettingsPanel
        tool="rooms"
        name="Rooms"
        part={{ data: [], error: null, at: 0 }}
        isSetUp
        extra={<p>Relays</p>}
        onSaved={async () => {}}
      />,
    );
    expect(html).toContain("<p>Relays</p>");
    expect(html).not.toContain("No settings");
  });
});
