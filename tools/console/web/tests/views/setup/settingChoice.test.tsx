// A setting that comes from a list: the saved value stays selected even when the list lacks
// it, and a live list shows `(reading the list…)` until it has been read.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { SettingRow } from "../../../src/api";
import { StoreProvider } from "../../../src/state";
import { SettingChoice } from "../../../src/views/setup";
import { SettingField } from "../../../src/views/setup/settings/SettingField";

const ROW: SettingRow = {
  id: "kernel.model",
  group: "",
  value: "hand",
  type: "str",
  level: "advanced",
  description: "",
  hint: "",
  min: null,
  max: null,
  choices: ["sonnet", "opus", "haiku"],
  choicesFrom: null,
  emptyLabel: "",
  unit: "",
  isPlaceholder: false,
  recommended: null,
  isModel: false,
};

function render(row: SettingRow, draft: string) {
  return renderToStaticMarkup(
    <StoreProvider loginKey={null}>
      <SettingChoice row={row} inputId="x" draft={draft} onChange={() => {}} textClassName="t" />
    </StoreProvider>,
  );
}

describe("SettingChoice", () => {
  it("keeps a saved value the fixed list lacks, selected", () => {
    const html = render(ROW, "hand");
    expect(html).toContain("hand (not available)");
    expect(html).toMatch(/<option value="hand" selected/);
  });

  it("shows a list setting's choices as checkboxes, keeping an off-list saved item checked", () => {
    const html = render({ ...ROW, type: "list", description: "Actions" }, "opus, old");
    expect(html).toMatch(/<input type="checkbox" checked=""[^>]*\/>opus/);
    expect(html).toMatch(/<input type="checkbox" checked=""[^>]*\/>old \(not available\)/);
    expect(html).toMatch(/<input type="checkbox"[^>]*\/>sonnet/);
  });

  it("says it is reading a live list on the first render", () => {
    const html = render({ ...ROW, choices: null, choicesFrom: "audiohub/voices" }, "bm_george");
    expect(html).toContain("bm_george (reading the list…)");
  });

  it("shows a model setting with model words and its recommended pick", () => {
    const choices = ["default", "sonnet", "opus"];
    const html = render({ ...ROW, isModel: true, recommended: "sonnet", choices }, "default");
    expect(html).toContain(">Use the default</option>");
    expect(html).toContain(">sonnet (recommended)</option>");
  });

  it("keeps the empty option listed once a value is chosen", () => {
    const row = { ...ROW, choices: null, choicesFrom: "mail/accounts", emptyLabel: "none (off)" };
    expect(render(row, "me@x.test")).toContain('<option value="">none (off)</option>');
  });
});

describe("SettingField", () => {
  it("spaces a number's hint from its unit and range", () => {
    const row: SettingRow = {
      ...ROW,
      type: "float",
      choices: null,
      hint: "1.0 is normal",
      unit: "times normal",
      min: 0.5,
      max: 2,
    };
    const html = renderToStaticMarkup(<SettingField row={row} draft="1" onChange={() => {}} />);
    expect(html.replace(/<!-- -->/g, "")).toContain("1.0 is normal times normal (0.5-2)");
  });
});
