// Public entry point of the state package.
export {
  actionLabel,
  actionProgress,
  confirmPrompt,
  DONE_SHOW_MS,
  doneClearsAt,
  lastActionRow,
  PENDING_MAX_MS,
  pendingActions,
  pendingRows,
  progressWords,
  quoteName,
  retryOrigin,
  sealPrompt,
  usePendingActions,
} from "./actions";
export type { ActionProgress, Sender, SendTarget } from "./actions";
export {
  boardButtons,
  boardIndexOf,
  boardRowKey,
  FIXED_ROWS,
  boardRows,
  boardTabWords,
  boardViewWords,
  isRowShowing,
  isTodoAvailable,
  NIGHT_REASON,
  NIGHT_VIEW,
  TODO_UNAVAILABLE_REASON,
} from "./boards";
export type { BoardRowInfo } from "./boards";
export {
  agentFix,
  agentLabel,
  askerName,
  chatTailKey,
  findAgent,
  isRowFor,
  streamsFor,
  targetAgent,
  treeUnreadTotal,
} from "./agents";
export type { AgentFix, AgentsState, LiveStream } from "./agents";
export { voiceButton } from "./voiceButton";
export type { VoiceButtonInfo } from "./voiceButton";
export { initialQuestions, openQuestions, roomText } from "./questions";
export type { QuestionsState } from "./questions";
export { claudeLink, PASTE_INTO_CLAUDE_NOTE } from "./claude";
export type { ClaudeLink } from "./claude";
export {
  chatNewCount,
  isLiveEnd,
  THINKING_IDLE_GRACE_MS,
  thinkingPhase,
  thinkingWords,
} from "./chat";
export type { ThinkingInput, ThinkingPhase } from "./chat";
export { initialState, reduce } from "./reducer";
export { startState } from "./start";
export type {
  AppState,
  Auth,
  ConsoleHealth,
  LocalDelivery,
  LocalMessage,
  Origin,
  StoreAction,
  View,
} from "./types";
export { readHashLink, startSession, takeHashKey, takeHashLink } from "./session";
export type { HashLink, SessionApi, SessionOutcome } from "./session";
export { StoreProvider, useStore } from "./store";
export {
  loadOpenSubagents,
  loadToolSwitchRows,
  saveToolSwitchRows,
  setSubagentsOpen,
} from "./prefs";
