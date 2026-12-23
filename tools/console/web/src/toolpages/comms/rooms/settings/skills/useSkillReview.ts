// The review of one room skill that is on screen, and what changed under it. Nothing old stays
// up while it is read again, so there is never an Approve over text the server has replaced.
import { useCallback, useEffect, useRef, useState } from "react";
import { getRoomSkill, parseRoomSkillReview } from "../../../../../api/rooms";
import type { RoomSkillReview } from "../../../../../api/rooms";
import { readErrorOf } from "../../../../../rooms";
import { changedSince } from "../../../../../skills";

export interface SkillReviewState {
  /** Null while it is being read, or after a failed read. */
  review: RoomSkillReview | null;
  failed: string | null;
  /** The paths that changed since the reader opened it; null when nothing did. */
  changed: string[] | null;
}

/** The refusal's fresh review; null when it sent none that can be read. */
export function reviewIn(body: unknown): RoomSkillReview | null {
  try {
    return parseRoomSkillReview(body);
  } catch {
    return null;
  }
}

export function useSkillReview(room: string, name: string) {
  const [state, setState] = useState<SkillReviewState>({
    review: null,
    failed: null,
    changed: null,
  });
  // The first and the last review shown, and which read is newest: a late reply sets nothing.
  const first = useRef<RoomSkillReview | null>(null);
  const last = useRef<RoomSkillReview | null>(null);
  const newest = useRef(0);

  const show = useCallback((review: RoomSkillReview, isRefused: boolean) => {
    const opened = (first.current ??= review);
    const isNew = last.current !== null && last.current.digest !== review.digest;
    last.current = review;
    // Since the reader opened it, so a second change doesn't drop the first from the list.
    setState((current) => ({
      review,
      failed: null,
      changed: isNew || isRefused ? changedSince(opened, review) : current.changed,
    }));
  }, []);

  const load = useCallback(
    async (isRefused: boolean) => {
      const mine = ++newest.current;
      try {
        const review = await getRoomSkill(room, name);
        if (mine === newest.current) show(review, isRefused);
      } catch (error) {
        const failed = readErrorOf(error).error;
        if (mine === newest.current) setState((current) => ({ ...current, failed }));
      }
    },
    [room, name, show],
  );

  useEffect(() => {
    void load(false);
    return () => {
      newest.current += 1;
    };
  }, [load]);

  /** Takes the old review down, then reads again. */
  const read = useCallback(
    (isRefused = false) => {
      setState((current) => ({ ...current, review: null, failed: null }));
      void load(isRefused);
    },
    [load],
  );

  /** The server refused the approval: what was on screen isn't what it has. */
  const refused = useCallback(
    (body: unknown) => {
      const review = reviewIn(body);
      if (!review) return void read(true);
      newest.current += 1;
      show(review, true);
    },
    [read, show],
  );

  return { ...state, read, refused };
}
