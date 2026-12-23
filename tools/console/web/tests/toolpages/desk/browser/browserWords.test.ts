// The Browser page's words: the tab and the summary for the four states the page tells apart.
import { expect, it } from "vitest";
import { browserTabWords, summaryWords } from "../../../../src/toolpages/desk/browser/browserWords";
import { parseBrowserView } from "../../../../src/toolpages/desk/browser/parse";

const view = (ok: boolean, rules: object, downloadsEnabled = true) => {
  const parsed = parseBrowserView({
    check: { ok, words: "x", fix: null },
    rules: {
      ok: true,
      profile: "desktop",
      file: "tools/browser/browser.toml",
      exists: true,
      editable: true,
      rules: {
        deny: [],
        always_confirm: ["purchase", "send", "delete"],
        patterns: [],
        confirm_timeout_s: 120,
        no_confirm_origins: [],
        ...rules,
      },
    },
    downloads: {
      enabled: downloadsEnabled,
      folder: "tools/browser/.downloads",
      total: 0,
      files: [],
    },
    cookies: null,
  });
  if (!parsed) throw new Error("view didn't parse");
  return parsed;
};
const sites = (n: number) => Array.from({ length: n }, (_, i) => `site${i}.com`);

it.each([
  ["normal", true, { allow: sites(12), allow_all: false }, "", "only 12 allowed sites", true],
  ["allow_all", true, { allow: [], allow_all: true }, "", "every site", true],
  ["no sites", true, { allow: [], allow_all: false }, "no sites allowed", "nothing yet", true],
  [
    "config problem",
    false,
    { allow: sites(1), allow_all: false },
    "config problem",
    "only 1 allowed site",
    true,
  ],
  ["downloads off", true, { allow: sites(2), allow_all: false }, "", "only 2 allowed sites", false],
])("%s: tab and summary words", (_, ok, rules, tab, sitesWords, downloadsOn) => {
  expect(browserTabWords(view(ok, rules, downloadsOn))).toBe(tab);
  expect(summaryWords(view(ok, rules, downloadsOn))).toBe(
    `${sitesWords} · asks before purchase, send, delete · downloads ${downloadsOn ? "on" : "off"}`,
  );
});

it("reads can't-read when the rules couldn't be shown", () => {
  const parsed = parseBrowserView({ check: { ok: false, words: "x" }, rules: null });
  expect(parsed && summaryWords(parsed)).toBe("can't read browser.toml");
});
