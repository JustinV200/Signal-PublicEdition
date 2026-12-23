// Settings > Models, abliterated: what a row says about its file, the version choice, and that
// the questions which give something put focus on the safe answer.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { CatalogModel, PinState } from "../../../src/api";
import { parseCatalog, parseModelSettings } from "../../../src/api";
import { AdvancedPicks, ModelTable } from "../../../src/models/settings";
import { Approval } from "../../../src/models/settings/models/PinPart";
import { StoreProvider } from "../../../src/state";
import { catalog, list, model, settings, source } from "./fixtures";

const save = async () => {};
const HASH = "ab".repeat(32);

const pin = (state: PinState["state"], extra: Partial<PinState> = {}): PinState => ({
  state,
  since: null,
  file: "",
  moreFiles: 0,
  size: 0,
  sha256: "",
  uploader: "",
  problem: "",
  pinnedOn: "2027-01-22",
  normal: "local/qwen",
  ...extra,
});
const other = (state: PinState["state"], extra: Partial<PinState> = {}): CatalogModel =>
  model("local/qwen-abliterated", { isAbliterated: true, pin: pin(state, extra) });

function page(found: CatalogModel, variant: Record<string, string> = {}) {
  const models = [model("local/qwen", { label: "qwen, local" }), found];
  const shown = settings({ abliterated: { writeRoles: [], rooms: false, variant } });
  const read = list(catalog(source("local", { models })));
  return renderToStaticMarkup(
    <StoreProvider loginKey={null}>
      <ModelTable list={read} settings={shown} save={save} />
    </StoreProvider>,
  );
}

describe("abliterated models in Settings", () => {
  it("says each pin state in words", () => {
    expect(page(other("none", { normal: null }))).toContain("Not pinned, so it can&#x27;t run.");
    expect(page(other("checking"))).toContain("Stop checking");
    expect(page(other("changed"))).toContain("its file changed since you pinned it");
    expect(page(other("cant_check", { problem: "Signal can't check it." }))).toContain(
      "Not pinned: Signal can&#x27;t check it.",
    );
    const pinned = page(other("pinned"));
    expect(pinned).toContain("Its normal version is qwen, local.");
    expect(pinned).toContain("Abliterated");
    expect(pinned).toContain("Runs only when you pick it.");
  });

  it("offers the version choice only with a pinned pair, off when the pin breaks", () => {
    expect(page(other("none", { normal: null }))).not.toContain("Version new agents get");
    expect(page(other("pinned"))).not.toContain("disabled");
    const broken = page(other("changed"));
    expect(broken).toContain("disabled");
    expect(broken).toContain("has to be pinned again first");
  });

  it("approval shows file, uploader and hash, with Cancel beside the yes", () => {
    const found = pin("to_approve", {
      file: "m.gguf",
      size: 17627968000,
      sha256: HASH,
      uploader: "someone",
      moreFiles: 1,
    });
    const html = renderToStaticMarkup(<Approval pin={found} onYes={() => {}} onNo={() => {}} />);

    for (const words of [
      "m.gguf and 1 more, 16.4 GB",
      "someone (from the folder name)",
      HASH,
      "Cancel",
    ])
      expect(html).toContain(words);
    const unnamed = renderToStaticMarkup(
      <Approval pin={{ ...found, uploader: "" }} onYes={() => {}} onNo={() => {}} />,
    );
    expect(unnamed).toContain("<input");
    expect(unnamed).toContain("say who made it first");
  });

  it("has five switches under Advanced, and none for writing in rooms", () => {
    const html = renderToStaticMarkup(
      <StoreProvider loginKey={null}>
        <AdvancedPicks settings={settings()} catalog={catalog()} ceiling={null} save={save} />
      </StoreProvider>,
    );

    expect(html).toContain("Act as Main, the agent that talks to you and can start others");
    expect(html).toContain("start other agents as managers");
    expect(html).toContain("building jobs");
    expect(html).toContain("reviewing jobs");
    expect(html).toContain("Answer in rooms, reading only");
    expect(html.match(/role="switch"/g)).toHaveLength(5);
    expect(html).not.toContain('aria-checked="true"');
  });

  it("reads the server's pin and settings, and never shows an unknown state as pinned", () => {
    const parsed = parseCatalog({
      sources: [{ source: "local", models: [{ ref: "local/a", pin: { state: "new" } }] }],
    });
    expect(parsed.sources[0].models[0].pin?.state).toBe("cant_check");
    const read = parseModelSettings({
      sources: {},
      abliterated: { write_roles: ["building", 3], variant: { a: "b", c: 1 } },
    });
    expect(read?.abliterated).toEqual({
      writeRoles: ["building"],
      rooms: false,
      variant: { a: "b" },
    });
  });
});
