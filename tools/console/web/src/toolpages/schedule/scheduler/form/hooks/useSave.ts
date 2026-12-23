// The form's Save (u13b plan 5.1): the status line, the words a refusal puts under fields, and the
// one write. A scheduler item and New go through `saveSchedule` (the scheduler words each field);
// a wait, a tool's schedule or a setup task goes through `saveForRow`. `hasPressed` turns true on
// the first Save or Test run press, which lets the preview's field errors show for fields the
// person hasn't touched.
import { useState } from "react";
import { saveSchedule } from "../../../../../api/scheduler";
import type { ScheduleRow } from "../../data/types";
import type { FieldErrors } from "../Field";
import type { FormDraft } from "../model/draft";
import { saveOutcome, summaryOf } from "../model/resultWords";
import { itemOf } from "../model/toItem";
import type { FormMode } from "../model/toItem";
import { saveForRow } from "../sources";
import type { PreviewState } from "./usePreview";

interface UseSaveArgs {
  row: ScheduleRow | undefined;
  mode: FormMode;
  draft: FormDraft;
  initial: FormDraft;
  preview: PreviewState;
  /** The saved row's list key (null when the scheduler didn't name a new item) and the status words. */
  onSaved: (rowKey: string | null, words: string) => void;
}

export interface SaveState {
  save: () => Promise<void>;
  isSaving: boolean;
  status: string;
  setStatus: (words: string) => void;
  refused: FieldErrors;
  setRefused: (byField: FieldErrors) => void;
  hasPressed: boolean;
  markPressed: () => void;
}

/** The save state and action for the open form. */
export function useSave({ row, mode, draft, initial, preview, onSaved }: UseSaveArgs): SaveState {
  const [refused, setRefused] = useState<FieldErrors>({});
  const [status, setStatus] = useState("");
  const [isSaving, setIsSaving] = useState(false);
  const [hasPressed, setHasPressed] = useState(false);
  const isOwn = !row || row.source === "scheduler";

  const saveOwn = async () => {
    const summary = summaryOf(draft, preview.status === "ok" ? preview.describe : "");
    const reply = await saveSchedule({
      ...(mode === "edit" && row?.itemId ? { id: row.itemId } : {}),
      item: itemOf(draft, mode),
      summary,
    });
    const outcome = saveOutcome(reply, summary);
    const itemId = outcome.itemId ?? row?.itemId ?? null;
    if (outcome.isSaved) return onSaved(itemId ? `scheduler:${itemId}` : null, outcome.words);
    setRefused(outcome.byField);
    setStatus(outcome.words);
  };

  const saveOther = async (other: ScheduleRow) => {
    const outcome = await saveForRow(other, draft, initial);
    if (outcome.isSaved) return onSaved(other.key, outcome.words);
    setRefused(outcome.byField);
    setStatus(outcome.words);
  };

  const save = async () => {
    setHasPressed(true);
    setIsSaving(true);
    setStatus("");
    setRefused({});
    try {
      await (isOwn ? saveOwn() : saveOther(row));
    } catch (error) {
      setStatus(`✗ Not saved: ${error instanceof Error ? error.message : String(error)}`);
    } finally {
      setIsSaving(false);
    }
  };

  return {
    save,
    isSaving,
    status,
    setStatus,
    refused,
    setRefused,
    hasPressed,
    markPressed: () => setHasPressed(true),
  };
}
