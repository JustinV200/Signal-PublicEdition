// The words and marks of the Texts page (ds4 comms spec 4, decisions 1 and 2): the phone as a
// word and a shape, a conversation's name, the tab words and the update counts. Pure.
import type { MarkShape } from "../../../ui";
import { quoteOutside } from "../shared";
import type { Conversation, NotifyCounts, PhoneInfo, TextsData } from "./parse";

/** rcs's own words when the phone can't be reached (`MESSAGES[PHONE_OFFLINE]`). */
const PHONE_OFFLINE_MESSAGE = "The owner's phone isn't reachable right now.";

/** The phone's state as a word and a mark. */
export interface PhoneLook {
  shape: MarkShape;
  word: string;
}

/** The phone block's state word: not paired, can't check, not syncing, unreachable, or fine. */
export function phoneLook(phone: PhoneInfo): PhoneLook {
  if (phone.paired === false) return { shape: "diamond", word: "not paired" };
  if (phone.paired === null) return { shape: "cross", word: "can't check" };
  if (!phone.isDaemonRunning) return { shape: "cross", word: "not syncing" };
  if (phone.phone === "unresponsive" || phone.message === PHONE_OFFLINE_MESSAGE) {
    return { shape: "half", word: "phone unreachable" };
  }
  return { shape: "disc", word: "paired and syncing" };
}

/** Words that beat the unread count on the tab: the phone isn't doing its job. */
const ATTENTION_WORDS = new Set(["not paired", "can't check", "not syncing"]);

/** Conversations with unread texts (a flag per conversation, not a count of texts). */
export function unreadCount(conversations: readonly Conversation[]): number {
  return conversations.filter((conversation) => conversation.isUnread).length;
}

/** The tab's words: a phone problem beats `N unread`; "" for nothing. */
export function textsTabWords(view: TextsData): string {
  const look = phoneLook(view.phone);
  if (ATTENTION_WORDS.has(look.word)) return look.word;
  const unread = unreadCount(view.conversations);
  return unread > 0 ? `${unread} unread` : "";
}

/** A conversation's name: `group · Dad, Sam`, else its name, else its number or first person. */
export function conversationName(conversation: Conversation): string {
  if (conversation.isGroup) return `group · ${conversation.participants.join(", ")}`;
  return conversation.name || conversation.participants[0] || "unknown";
}

/**
 * Ask Main's starter for an unread conversation: `About my texts with "Mom" (outside text): `.
 * A name can be another person's (a group's name, a sender's), so it goes in quoted and labelled.
 */
export function textsAskText(conversation: Conversation): string {
  return `About my texts with ${quoteOutside(conversationName(conversation))}: `;
}

/** `3 of 10 this hour · 1 queued`: what the owner was texted as updates. */
export function updatesWords(notify: NotifyCounts): string {
  return `${notify.sentThisHour} of ${notify.cap} this hour · ${notify.queued} queued`;
}
