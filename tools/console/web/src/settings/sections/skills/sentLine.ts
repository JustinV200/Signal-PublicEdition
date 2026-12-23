// Settings > Skills: whether the "Sent to Main" line shows. It shows from Start until the
// first Making row appears, and never again after that, even when the make ends.

/** What can change the line: Start was sent, or the Making rows changed. */
export type SentEvent = { kind: "started" } | { kind: "making"; makingIds: string };

/** The next value of "the line shows", given the current one and what just happened. */
export function nextSentPending(isPending: boolean, event: SentEvent): boolean {
  if (event.kind === "started") return true;
  return event.makingIds === "" ? isPending : false;
}
