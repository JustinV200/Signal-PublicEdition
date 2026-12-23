// Chat, asks and the thread's side calls (contract 4.4).
import { postRoom } from "../request";
import { text, textOrNull } from "../parse";
import type { ThreadName } from "../types";

/** Posts to the chat. */
export const sendChat = (room: string, message: string) =>
  postRoom(room, "chat", { text: message }, (reply) => ({
    hash: text(reply.hash),
    at: text(reply.at),
  }));

/** A room skill is the text `/<name> …`. `runner` is the key of the PC that runs it. */
export const askAgent = (room: string, message: string) =>
  postRoom(room, "ask", { text: message }, (reply) => ({
    hash: text(reply.hash),
    runner: textOrNull(reply.runner),
  }));

/** Compacts the agent thread. */
export const compactThread = (room: string) => postRoom(room, "compact", {});
/** Clears the agent thread. */
export const clearThread = (room: string) => postRoom(room, "clear", {});

/** Stops your own ask. */
export const stopAsk = (room: string, ask?: string) =>
  postRoom(room, "stop", ask === undefined ? {} : { ask }, (reply) => ({
    stopped: reply.stopped === true,
  }));

/** The `/context` or `/cost` readout. */
export const getAgentInfo = (room: string, what: "context" | "cost") =>
  postRoom(room, "agent-info", { what }, (reply) => ({ text: text(reply.text) }));

/** Marks a thread read up to `hash`. */
export const markRead = (room: string, thread: ThreadName, hash: string) =>
  postRoom(room, "read", { thread, hash });

/** Says whether you are typing. */
export const setTyping = (room: string, typing: boolean) => postRoom(room, "typing", { typing });

/** A 45 s lease on live updates: send on open and every 20 s while visible. */
export const watchRoom = (room: string) => postRoom(room, "watch", {});
