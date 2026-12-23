// The review page's hook on readReview: null until the review on screen has been read.
import { useEffect, useState } from "react";
import type { Review } from "../../../api";
import { Kept } from "./kept";
import { readInTurns } from "./readReview";
import type { Reading } from "./readReview";

/** The reading of `review` once it is done, or "failed"; null until then. */
export function useReading(review: Review): Reading | "failed" | null {
  const [stored, setStored] = useState<Kept<Review, Reading | "failed"> | null>(null);
  useEffect(() => readInTurns(review, (value) => setStored(new Kept(review, value))), [review]);
  return stored?.for(review) ?? null;
}
