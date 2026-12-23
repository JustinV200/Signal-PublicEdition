// What each file's block has been asked for in the reading on screen: opened, drawn on,
// switched to the whole file. Held for the whole page, so it can count what isn't shown.
import { useState } from "react";
import type { Asked } from "../reviewModel";
import { Kept } from "./kept";
import type { Reading } from "./readReview";

const NONE: ReadonlyMap<number, Asked> = new Map();

/** What was asked of `reading`'s rows; `ask` sets one, `askAll` all. A new reading starts empty. */
export function useAsked(reading: Reading | "failed" | null) {
  const [stored, setStored] = useState<Kept<Reading, ReadonlyMap<number, Asked>> | null>(null);
  const isRead = reading !== null && reading !== "failed";
  const asked = (isRead && stored?.for(reading)) || NONE;
  const askAll = (next: ReadonlyMap<number, Asked>) => {
    if (isRead) setStored(new Kept(reading, next));
  };
  const ask = (index: number, next: Asked) => askAll(new Map(asked).set(index, next));
  return { asked, ask, askAll };
}
