// The summary rule: a summary is shown or dropped, never swapped, and every tick belongs to the
// one on screen. So what is confirmed is exactly what was seen. Pure; every time is
// performance.now().
import type { confirmJoin, ReportTick, RoomSummary } from "../../../../../api/rooms";
import { emailBlock } from "../../shared";
import type { EmailDraft } from "../../shared";

export interface SummaryForm {
  isTrusted: boolean;
  ticks: ReportTick[];
  email: EmailDraft;
}

export interface SummaryState {
  shown: { summary: RoomSummary; shownAt: number } | null;
  form: SummaryForm;
  /** A summary was dropped because the room changed. */
  isChanged: boolean;
}

export type SummaryEvent =
  | { type: "read"; summary: RoomSummary; now: number }
  | { type: "form"; form: SummaryForm }
  | { type: "drop" };

/** A summary must have been on screen this long before it can be confirmed. */
export const ARM_MS = 1500;

export const initialSummaryState = (email: EmailDraft): SummaryState => ({
  shown: null,
  form: { isTrusted: false, ticks: [], email },
  isChanged: false,
});

export function summaryState(state: SummaryState, event: SummaryEvent): SummaryState {
  const unticked = { isTrusted: false, ticks: [], email: state.form.email };
  switch (event.type) {
    case "read":
      if (state.shown) return state;
      return { ...state, shown: { summary: event.summary, shownAt: event.now }, form: unticked };
    case "form":
      return state.shown ? { ...state, form: event.form } : state;
    case "drop":
      return { shown: null, form: unticked, isChanged: true };
  }
}

/** Full trust, or a daemon that warns: the owner must say they know the members. */
export const showsTrust = (summary: RoomSummary): boolean =>
  summary.mode === "full_trust" || summary.fullTrustWarning !== null;

/** Why this can't be confirmed yet, in words; null when it can. */
export function confirmBlock(
  purpose: "join" | "opt_in",
  state: SummaryState,
  now: number,
): string | null {
  if (!state.shown || now - state.shown.shownAt < ARM_MS) return "one moment";
  if (showsTrust(state.shown.summary) && !state.form.isTrusted) {
    return "tick I know these people first";
  }
  return purpose === "join" ? emailBlock(state.form.email) : null;
}

/** What `join-confirm` sends; null while it is blocked. The ticks go every time, `[]` included. */
export function confirmBody(
  state: SummaryState,
  now: number,
): Parameters<typeof confirmJoin>[1] | null {
  if (!state.shown || confirmBlock("join", state, now) !== null) return null;
  const { isTrusted, ticks, email } = state.form;
  return {
    summary: state.shown.summary.hash,
    email: email.address,
    emailConsent: email.isAgreed,
    trustConfirm: isTrusted,
    optIn: ticks,
  };
}
