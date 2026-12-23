// The Vault page's words: a login's four tags, the summary with and without refusals, the tab.
import { expect, it } from "vitest";
import { parseVaultView } from "../../../../src/toolpages/desk/vault/parse";
import {
  loginLook,
  summaryWords,
  vaultTabWords,
} from "../../../../src/toolpages/desk/vault/vaultWords";

const fill = (result: string) => ({
  at: "2026-12-15T10:00:00Z",
  result,
  host: null,
  isAuto: false,
});

it.each([
  [null, "ring", "never filled", null],
  [fill("filled"), "check", "last filled", null],
  [fill("denied"), "cross", "last denied", null],
  [fill("origin_mismatch"), "cross", "last refused", "origin mismatch"],
])("tag %#", (last, shape, word, reason) => {
  expect(loginLook(last)).toEqual({ shape, word, reason });
});

const view = (fills: number, refused: number) => {
  const parsed = parseVaultView({
    logins: [{ id: "github", name: "GitHub", origins: [], confirm: "always", last_fill: null }],
    fills_today: fills,
    refused_today: refused,
  });
  if (!parsed) throw new Error("view didn't parse");
  return parsed;
};

it.each([
  [
    2,
    1,
    "2 fills today",
    "1 login · 2 fills today · 1 refused · usernames and passwords never show here",
  ],
  [0, 0, "", "1 login · 0 fills today · usernames and passwords never show here"],
])("%i fills, %i refused: tab and summary words", (fills, refused, tab, summary) => {
  expect(vaultTabWords(view(fills, refused))).toBe(tab);
  expect(summaryWords(view(fills, refused))).toBe(summary);
});
