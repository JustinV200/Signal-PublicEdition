// The Texts page: the error block offers `rcs pair` only for a phone that isn't paired (a
// check that couldn't run shows rcs's own words), and Advanced names the engine's version.
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { ListState } from "../../../../src/toolpages/frame";
import { TextsAdvanced } from "../../../../src/toolpages/comms/rcs/TextsAdvanced";
import { TextsView } from "../../../../src/toolpages/comms/rcs/TextsView";

const STATE = { askMain: () => {}, refresh: () => {} } as unknown as ListState;
const PHONE = { phone: "", daemon_running: true, last_sync: null, warnings: [] };

describe("Texts", () => {
  it.each([
    ["can't check", { ...PHONE, paired: null, message: "gmcli took too long and was stopped." }],
    ["not paired", { ...PHONE, paired: false, message: "The pairing has expired." }],
  ])("the error block offers rcs pair only when not paired: %s", (name, phone) => {
    const html = renderToStaticMarkup(
      <TextsView data={{ phone, conversations: [] }} state={STATE} />,
    );
    expect(html.includes("rcs pair")).toBe(name === "not paired");
    if (name === "can't check") expect(html).toContain("gmcli took too long and was stopped.");
  });

  it("Advanced names the engine's version", () => {
    const data = {
      extra: { engine: "gmcli v1.2.0", engine_path: "tools/rcs/.state/bin/gmcli.exe", notify: {} },
      settings: [],
      status: null,
    };
    const html = renderToStaticMarkup(<TextsAdvanced data={data as never} />);
    expect(html).toContain("gmcli v1.2.0 · hash checked on every run");
  });
});
