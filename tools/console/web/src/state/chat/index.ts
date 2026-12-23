// Entry point of state/chat: the chat log's row transitions and reads.
export { isLiveEnd } from "./liveEnd";
export { THINKING_IDLE_GRACE_MS, thinkingPhase, thinkingWords } from "./thinking";
export type { ThinkingInput, ThinkingPhase } from "./thinking";
export { acceptSend, addRow, chatNewCount, markChatSeen } from "./rows";
