// The model settings shown and how one is saved: the state stream's copy, or the reply to the
// last save until the stream brings a newer one.
import { useState } from "react";
import { saveChoice } from "../../api";
import type { ModelSettings } from "../../api";

export type SaveChoice = (field: string, value: unknown) => Promise<void>;

export function useChoices(server: ModelSettings): { settings: ModelSettings; save: SaveChoice } {
  const [saved, setSaved] = useState<{ base: ModelSettings; value: ModelSettings } | null>(null);
  const save: SaveChoice = async (field, value) => {
    const reply = await saveChoice(field, value);
    setSaved({ base: server, value: reply });
  };
  // A new object from the stream outdates the reply.
  return { settings: saved && saved.base === server ? saved.value : server, save };
}
