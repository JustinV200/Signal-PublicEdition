// KeyForge's words, pure: the tab words, the summary line and whether the model is in place.
import { formatSize } from "../shared";
import type { KeyforgeView } from "./parse";

const MODEL_MISSING = "model missing";

/** Whether either model file is missing. */
export function isModelMissing(view: KeyforgeView): boolean {
  return view.modelFiles.checkpoint === null || view.modelFiles.stats === null;
}

/** The tab's words: `model missing`, else "" (nothing to say). */
export function keyforgeTabWords(view: KeyforgeView): string {
  return isModelMissing(view) ? MODEL_MISSING : "";
}

const count = (n: number, noun: string) => `${n} ${noun}${n === 1 ? "" : "s"}`;

/** `model 705 MB · 2 adapters · 3 CSVs` (`model missing` in place of the size). */
export function summaryWords(view: KeyforgeView): string {
  const model = isModelMissing(view)
    ? MODEL_MISSING
    : `model ${formatSize(view.modelFiles.checkpoint ?? 0)}`;
  return `${model} · ${count(view.adapters.length, "adapter")} · ${count(view.output.total, "CSV")}`;
}
