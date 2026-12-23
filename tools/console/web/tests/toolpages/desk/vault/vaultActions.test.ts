// The Vault action reply is read at the page's boundary: only {ok: boolean, words: text} is kept.
import { expect, it } from "vitest";
import { parseVaultOutcome } from "../../../../src/toolpages/desk/vault/actions/vaultActions";

it("keeps ok and words, and reads anything else as unreadable", () => {
  expect(parseVaultOutcome({ ok: true, words: "Added GitHub", reason: "added" })).toEqual({
    ok: true,
    words: "Added GitHub",
  });
  for (const raw of [null, {}, { ok: "yes", words: "x" }, { ok: true, words: "" }]) {
    expect(parseVaultOutcome(raw)).toMatchObject({ ok: false });
  }
});
