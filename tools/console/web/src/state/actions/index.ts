// Entry point of state/actions: everything about a request the page sends.
// `store.tsx` imports `./sending` directly instead of this file, because
// `usePendingActions` here imports the store back.
export { actionLabel, quoteName } from "./actionLabels";
export { sealPrompt } from "./sealPrompt";
export {
  actionProgress,
  PENDING_MAX_MS,
  pendingActions,
  pendingRows,
  progressWords,
} from "./actionProgress";
export type { ActionProgress } from "./actionProgress";
export { confirmPrompt } from "./confirmRule";
export { DONE_SHOW_MS, doneClearsAt, lastActionRow } from "./lastActionRow";
export { retryOrigin } from "./sending";
export type { Sender, SendTarget } from "./sending";
export { usePendingActions } from "./usePendingActions";
