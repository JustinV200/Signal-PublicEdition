// Public entry point of the "what you agree to" screen, shared by join and opt-in.
export { createRounds } from "./rounds";
export type { Ticket } from "./rounds";
export { ARM_MS, confirmBlock, confirmBody, summaryState } from "./summaryState";
export type { SummaryEvent, SummaryForm, SummaryState } from "./summaryState";
export { SummaryView } from "./SummaryView";
export type { SummaryViewProps } from "./SummaryView";
export { useSummary } from "./useSummary";
