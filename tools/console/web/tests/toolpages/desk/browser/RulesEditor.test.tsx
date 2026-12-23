// The editor's first paint, as static markup (the suite has no DOM): the no-sites line shows for
// an empty allowlist, the mode radios keep their words, and the held-back banner lists each
// change with a word for whether it lets the browser do more, with both buttons.
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { PendingBanner } from "../../../../src/toolpages/desk/browser/rules/PendingBanner";
import { SiteAccess } from "../../../../src/toolpages/desk/browser/rules/SiteAccess";
import { parseRulesRead } from "../../../../src/toolpages/desk/browser/rules/model/rulesModel";
import type { Rules } from "../../../../src/toolpages/desk/browser/rules/model/rulesModel";

const rules = (extra: Partial<Rules> = {}): Rules => ({
  allow: [],
  deny: [],
  isAllowAll: false,
  alwaysConfirm: ["purchase", "send", "delete"],
  patterns: [],
  confirmTimeoutS: 120,
  noConfirmOrigins: [],
  ...extra,
});
const access = (draft: Rules) =>
  renderToStaticMarkup(
    <SiteAccess idPrefix="t" draft={draft} errors={{}} onChange={() => undefined} />,
  );

it("says so, in words, when no site is allowed", () => {
  expect(access(rules())).toContain(
    "No sites allowed yet, so the browser can&#x27;t open anything. Add a site below.",
  );
  expect(access(rules({ allow: ["github.com"] }))).not.toContain("No sites allowed yet");
});

it("keeps the allowed list in view's words when All sites is chosen", () => {
  const html = access(rules({ isAllowAll: true, allow: ["github.com"] }));
  expect(html).toContain("Every visit is logged.");
  expect(html).toContain("Your allowed list (1 site) is kept");
  expect(html).not.toContain("Allowed sites");
});

it("renders a held-back change as text, with its word and both buttons", () => {
  const read = parseRulesRead({
    profile: "desktop",
    file: "tools/browser/browser.toml",
    editable: true,
    rules: {},
    file_rules: {},
    pending: [
      { words: "Allow site: <img src=x onerror=alert(1)>", looser: true },
      { words: "Ask before: sends", looser: false },
    ],
  });
  if (!read) throw new Error("didn't parse");
  const html = renderToStaticMarkup(
    <PendingBanner read={read} onReview={() => undefined} onPutBack={() => undefined} />,
  );
  expect(html).not.toContain("<img");
  expect(html).toContain("Lets it do more:");
  expect(html).toContain("Stricter:");
  expect(html).toContain("Review and allow");
  expect(html).toContain("Put back the allowed rules");
});
