// The Browser page's words, pure: the tab and the summary line. The sites headline itself is the
// rules editor's (rules/model/rulesWords.ts); the summary reuses it without its lead.
import type { BrowserView } from "./parse";
import { HEADLINE_LEAD, headlineWords, isBlockingEverything } from "./rules/model/rulesWords";

const CONFIG_PROBLEM = "config problem";
const NO_SITES = "no sites allowed";
const UNREADABLE = "can't read browser.toml";

/** True when the allowlist is empty and All sites is off: the browser blocks every site. */
export function isNoSiteAllowed(view: BrowserView): boolean {
  const rules = view.rules?.rules;
  return rules ? isBlockingEverything(rules) : false;
}

/** The tab's words: `config problem`, `no sites allowed`, else "" (nothing to say). */
export function browserTabWords(view: BrowserView): string {
  if (!view.check.isOk) return CONFIG_PROBLEM;
  return isNoSiteAllowed(view) ? NO_SITES : "";
}

/** `only 12 allowed sites · asks before purchase, send, delete · downloads on`. */
export function summaryWords(view: BrowserView): string {
  const { downloads } = view;
  const rules = view.rules?.rules;
  const sites = rules ? headlineWords(rules).slice(HEADLINE_LEAD.length) : UNREADABLE;
  const asks = rules ? `asks before ${rules.alwaysConfirm.join(", ") || "nothing"}` : "";
  const saves =
    downloads.isEnabled === null ? "" : `downloads ${downloads.isEnabled ? "on" : "off"}`;
  return [sites, asks, saves].filter(Boolean).join(" · ");
}
