// What is signed is what was on screen: random reads (late ones too), ticks, drops and clock
// steps, and whenever Join could send something it must match the summary shown.
import { describe, expect, it } from "vitest";
import type { RoomSummary } from "../../../../../src/api/rooms";
import { createRounds } from "../../../../../src/toolpages/comms/rooms/join/summary/rounds";
import type { Ticket } from "../../../../../src/toolpages/comms/rooms/join/summary/rounds";
import {
  ARM_MS,
  confirmBody,
  initialSummaryState,
  summaryState,
  type SummaryEvent,
  type SummaryState,
} from "../../../../../src/toolpages/comms/rooms/join/summary/summaryState";

const EMAIL = { address: "a@b.co", isAgreed: true, isOpen: false };

const summaryOf = (hash: string) =>
  ({ hash, mode: "full_trust", fullTrustWarning: null }) as RoomSummary;

function seeded(seed: number) {
  let state = seed;
  return (below: number) => {
    state = (state * 48271) % 2147483647;
    return state % below;
  };
}

function runSequence(seed: number): number {
  const pick = seeded(seed);
  const rounds = createRounds();
  let state: SummaryState = initialSummaryState(EMAIL);
  let now = 0;
  const sent: { ticket: Ticket; hash: string; round: number; order: number }[] = [];
  let round = 0;
  let order = 0;
  let landed = 0;
  // Since the summary on screen appeared.
  let ticked = { isTrusted: false, ticks: [] as string[] };
  let bodies = 0;
  const send = (event: SummaryEvent) => {
    const before = state.shown;
    state = summaryState(state, event);
    if (state.shown !== before) ticked = { isTrusted: false, ticks: [] };
    if (before && event.type !== "drop") expect(state.shown, `seed ${seed}`).toBe(before);
  };

  for (let step = 0; step < 60; step += 1) {
    const action = pick(8);
    if (action === 0) {
      sent.push({ ticket: rounds.start(), hash: `h${pick(3)}`, round, order: (order += 1) });
    } else if (action === 1 && sent.length) {
      const [reply] = sent.splice(pick(sent.length), 1);
      const isCurrent = reply.round === round && reply.order >= landed;
      expect(rounds.take(reply.ticket), `seed ${seed} step ${step}`).toBe(isCurrent);
      if (isCurrent) {
        landed = reply.order;
        send({ type: "read", summary: summaryOf(reply.hash), now });
      }
    } else if (action === 2) {
      const form = { ...state.form, isTrusted: pick(3) !== 0 };
      send({ type: "form", form });
      if (state.shown) ticked.isTrusted = form.isTrusted;
    } else if (action === 3) {
      const ticks = pick(2) ? (["files"] as const) : (["scripts", "information"] as const);
      send({ type: "form", form: { ...state.form, ticks: [...ticks] } });
      if (state.shown) ticked.ticks = [...ticks];
    } else if (action === 4 && pick(3) === 0) {
      rounds.next();
      round += 1;
      send({ type: "drop" });
      expect(state.form, `seed ${seed}`).toEqual({ isTrusted: false, ticks: [], email: EMAIL });
    } else {
      now += pick(900);
    }
    const body = confirmBody(state, now);
    if (!body) continue;
    bodies += 1;
    const label = `seed ${seed} step ${step}`;
    expect(body.summary, label).toBe(state.shown?.summary.hash);
    expect(now - (state.shown?.shownAt ?? now), label).toBeGreaterThanOrEqual(ARM_MS);
    expect(body.trustConfirm && ticked.isTrusted, label).toBe(true);
    expect(body.optIn, label).toEqual(ticked.ticks);
  }
  return bodies;
}

describe("the summary rule", () => {
  it("only ever confirms the summary on screen, with ticks given while it was", () => {
    let bodies = 0;
    for (let seed = 1; seed <= 300; seed += 1) bodies += runSequence(seed);
    // The sequences do reach a confirmable state.
    expect(bodies).toBeGreaterThan(100);
  });
});
