// The Whiteboard's settings layout against setup's schema (it cannot name a key setup lacks or
// offer a slider range setup would refuse), and the slider's duration words.
import { readFileSync } from "node:fs";
import { describe, expect, it } from "vitest";
import { WHITEBOARD_SETTINGS } from "../../../../src/toolpages/hardware/whiteboard/settings/settingsLayout";
import { formatDuration } from "../../../../src/toolpages/hardware/whiteboard/settings/settingWords";

interface SchemaSetting {
  key: string;
  min?: number;
  max?: number;
}
const SCHEMA_PATH = "../../../../../../setup/src/signal_setup/data/settings/whiteboard.json";
const schema: { settings: SchemaSetting[] } = JSON.parse(
  readFileSync(new URL(SCHEMA_PATH, import.meta.url), "utf-8"),
);
const byKey = new Map(schema.settings.map((setting) => [setting.key, setting]));
const fields = WHITEBOARD_SETTINGS.sections.flatMap((section) => section.fields);

describe("whiteboard settings layout", () => {
  it("names only schema keys and keeps each slider inside the schema's bounds", () => {
    for (const field of fields) {
      const setting = byKey.get(field.id);
      expect(setting, field.id).toBeDefined();
      if (field.control?.kind !== "slider") continue;
      expect(field.control.min, field.id).toBeGreaterThanOrEqual(setting?.min ?? -Infinity);
      expect(field.control.max, field.id).toBeLessThanOrEqual(setting?.max ?? Infinity);
    }
  });

  it.each([
    [45, "45 s"],
    [600, "10 min"],
    [3600, "1 h"],
    [5400, "1 h 30 min"],
  ])("formatDuration(%d)", (seconds, words) => {
    expect(formatDuration(seconds)).toBe(words);
  });
});
