// KeyForge's words: the tab and summary for a model that is ready and one that is missing.
import { expect, it } from "vitest";
import {
  keyforgeTabWords,
  summaryWords,
} from "../../../../src/toolpages/desk/keyforge/keyforgeWords";
import { parseKeyforgeView } from "../../../../src/toolpages/desk/keyforge/parse";

const view = (checkpoint: number | null) => {
  const parsed = parseKeyforgeView({
    check: { ok: checkpoint !== null, words: "x", fix: null },
    model_dir: "C:\\m",
    users_dir: "C:\\u",
    model_files: { "best_model.pt": checkpoint, "cont_stats.json": 2048 },
    tokenizer_cached: true,
    adapters: [
      { name: "alex", bytes: 5, modified: null },
      { name: "ana", bytes: 6, modified: null },
    ],
    output: { dir: "tools/keyforge/output", total: 3, files: [] },
  });
  if (!parsed) throw new Error("view didn't parse");
  return parsed;
};

it.each([
  ["ready", 739246080, "", "model 705 MB · 2 adapters · 3 CSVs"],
  ["missing", null, "model missing", "model missing · 2 adapters · 3 CSVs"],
])("%s: tab and summary words", (_, checkpoint, tab, summary) => {
  expect(keyforgeTabWords(view(checkpoint))).toBe(tab);
  expect(summaryWords(view(checkpoint))).toBe(summary);
});
