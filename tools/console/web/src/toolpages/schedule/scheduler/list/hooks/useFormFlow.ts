// The form's place in the page: which form is open (none, New, or Edit of a row), the row a save
// just made (held first and raised until the form opens again or a filter changes), the toolbar's
// status line, and returning focus to the button that opened the form when it closes.
import { useEffect, useRef, useState } from "react";
import { displayName } from "../../data/rowWords";
import type { ScheduleRow } from "../../data/types";
import { editId, NEW_ID } from "./openerIds";

export type FormTarget = { mode: "new" } | { mode: "edit"; row: ScheduleRow } | null;

/** Focuses the button inside the opener span `id`, or `New` when that row is gone. */
function focusOpener(id: string): void {
  const opener = document.getElementById(id) ?? document.getElementById(NEW_ID);
  opener?.querySelector("button")?.focus();
}

export interface FormFlow {
  form: FormTarget;
  /** The key of the row the last save made or changed; null for none. */
  pinnedKey: string | null;
  /** The toolbar's result line (`✓ Saved: ...`). */
  status: string;
  openNew: () => void;
  openEdit: (row: ScheduleRow) => void;
  close: () => void;
  /** A save worked: close, pin the row (by its list key), say so, and re-check and re-read. */
  saved: (rowKey: string | null, words: string) => void;
  unpin: () => void;
}

/** The sheet header's title for the open form: none (the page's own), New, or Edit of a row. */
export function formTitle(form: FormTarget): string | undefined {
  if (form === null) return undefined;
  return form.mode === "new" ? "New schedule" : `Edit: ${displayName(form.row)}`;
}

/** The form state for the page; `refresh` re-checks and re-reads the list after a save. */
export function useFormFlow(refresh: () => void): FormFlow {
  const [form, setForm] = useState<FormTarget>(null);
  const [pinnedKey, setPinnedKey] = useState<string | null>(null);
  const [status, setStatus] = useState("");
  const openerId = useRef(NEW_ID);
  const wantsFocus = useRef(false);

  // The list is back on screen once `form` is null: only then does the opener exist again.
  useEffect(() => {
    if (form !== null || !wantsFocus.current) return;
    wantsFocus.current = false;
    focusOpener(openerId.current);
  }, [form]);

  const open = (target: FormTarget, opener: string) => {
    openerId.current = opener;
    setPinnedKey(null);
    setStatus("");
    setForm(target);
  };
  const close = () => {
    wantsFocus.current = true;
    setForm(null);
  };
  return {
    form,
    pinnedKey,
    status,
    openNew: () => open({ mode: "new" }, NEW_ID),
    openEdit: (row) => open({ mode: "edit", row }, editId(row.key)),
    close,
    saved: (rowKey, words) => {
      setPinnedKey(rowKey);
      setStatus(words);
      close();
      refresh();
    },
    unpin: () => setPinnedKey(null),
  };
}
