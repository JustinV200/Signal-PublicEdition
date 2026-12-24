// The one open form, held outside the section so typed text survives a page switch and a
// refused save: only Save (when it works) and Cancel drop it.
import { useSyncExternalStore } from "react";
import { saveNamedManager } from "../../../../api";
import type { NamedManager } from "../../../../api";
import { createHeld } from "../held";
import { applySaved } from "../listStore";

/** What the form holds; `""` for the model and folder is the first option. */
export interface FormFields {
  name: string;
  model: string;
  repo: string;
  instructions: string;
}

export interface FormState {
  /** null: no form open. `id` null: a new manager. */
  form: (FormFields & { id: string | null }) | null;
  isSaving: boolean;
  /** Why the last save was refused. */
  problem: string | null;
}

const held = createHeld<FormState>({ form: null, isSaving: false, problem: null });

/** Opens the form on `manager`, or empty for a new one. */
export function openForm(manager: NamedManager | null): void {
  const form = {
    id: manager?.id ?? null,
    name: manager?.name ?? "",
    model: manager?.model ?? "",
    repo: manager?.repo ?? "",
    instructions: manager?.instructions ?? "",
  };
  held.set({ form, problem: null });
}

export function changeForm(patch: Partial<FormFields>): void {
  const { form } = held.get();
  if (form) held.set({ form: { ...form, ...patch } });
}

export function closeForm(): void {
  held.set({ form: null, problem: null });
}

/** Saves the open form; resolves when the server has answered. A refusal keeps the form. */
export async function saveForm(): Promise<void> {
  const { form, isSaving } = held.get();
  if (!form || isSaving) return;
  held.set({ isSaving: true, problem: null });
  const { id, name, model, repo, instructions } = form;
  const fields = { name, model: model || null, repo: repo || null, instructions };
  try {
    const saved = await saveNamedManager(id === null ? fields : { id, ...fields });
    void applySaved(saved);
    held.set({ form: null, isSaving: false });
  } catch (error) {
    held.set({ isSaving: false, problem: error instanceof Error ? error.message : String(error) });
  }
}

/** The current state, outside React. */
export const formState = held.get;

export function useForm(): FormState {
  return useSyncExternalStore(held.subscribe, held.get, held.get);
}
