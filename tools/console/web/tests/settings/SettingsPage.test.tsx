// The new Settings page as markup: the real glob finds the sections in order, and the `setup`
// view opens Tools on the wizard. (Rendered without a DOM, so the look switcher gets a stub.)
import { renderToStaticMarkup } from "react-dom/server";
import { beforeAll, describe, expect, it, vi } from "vitest";
import { SettingsPage } from "../../src/settings";
import { StoreProvider } from "../../src/state";
import type { View } from "../../src/state";

describe("SettingsPage", () => {
  beforeAll(() => {
    vi.stubGlobal("document", { documentElement: { dataset: { theme: "quiet-desk" } } });
  });

  it.each<[View, string]>([
    ["system", "Reading setup status…"],
    ["setup", "Back to the tool list"],
  ])("on the %s view", (view, shown) => {
    const html = renderToStaticMarkup(
      <StoreProvider loginKey={null} startAt={{ view: view, tool: null, agent: null }}>
        <SettingsPage />
      </StoreProvider>,
    );
    expect(html).toContain(shown);
    if (view === "system") {
      const titles = [...html.matchAll(/<section[^>]*aria-label="([^"]+)"/g)].map((m) => m[1]);
      expect(html).toContain('id="settings-skills"');
      expect(titles).toEqual([
        "Tools",
        "Skills",
        "Appearance",
        "Models",
        "Named managers",
        "Full auto",
        "Advanced",
        "Console health",
        "Devices",
        "Header usage",
      ]);
    }
  });
});
