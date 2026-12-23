// How the Rooms screens hear the live stream: the store ignores `room.*` events, and
// state/useConnection.ts publishes them here. A plain listener set, no replay.
import type { ServerEvent } from "../types";
import type { RoomEvent } from "./types";

type Listener<T> = (value: T) => void;

const eventListeners = new Set<Listener<RoomEvent>>();
const resyncListeners = new Set<Listener<void>>();

function subscribe<T>(set: Set<Listener<T>>, listener: Listener<T>): () => void {
  set.add(listener);
  return () => void set.delete(listener);
}

function publish<T>(set: Set<Listener<T>>, value: T): void {
  for (const listener of set) {
    try {
      listener(value);
    } catch (error) {
      // One screen's bug must not stop the others hearing the stream.
      console.error("a rooms listener failed", error);
    }
  }
}

export const isRoomEvent = (event: ServerEvent): event is RoomEvent =>
  event.type.startsWith("room.");

export const publishRoomEvent = (event: RoomEvent): void => publish(eventListeners, event);

/** @returns the unsubscribe function. */
export const subscribeRoomEvents = (listener: Listener<RoomEvent>): (() => void) =>
  subscribe(eventListeners, listener);

/** The stream (re)opened: nothing is replayed, so re-read what is shown. */
export const publishRoomResync = (): void => publish(resyncListeners, undefined);

/** @returns the unsubscribe function. */
export const subscribeRoomResync = (listener: () => void): (() => void) =>
  subscribe(resyncListeners, listener);
