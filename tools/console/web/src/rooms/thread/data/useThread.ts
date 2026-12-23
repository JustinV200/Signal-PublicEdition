// The hook on one thread's store (threadStore.ts). It opens a store while the thread is on screen
// and closes it after, so no old message or error comes back with a room you rejoined.
import { useCallback, useEffect, useLayoutEffect, useRef, useSyncExternalStore } from "react";
import { getThread, subscribeRoomEvents, subscribeRoomResync } from "../../../api/rooms";
import type { ThreadName } from "../../../api/rooms";
import { useStore } from "../../../state";
import { createThread, NOT_READ } from "./threadStore";
import type { ThreadStore, ThreadView } from "./threadStore";

const DEPS = { getThread, onEvent: subscribeRoomEvents, onResync: subscribeRoomResync };
/** The first read reaches the unread messages, and a few before them, within these. */
const FIRST_MIN = 50;
const FIRST_MAX = 200;
const BEFORE_UNREAD = 10;

export interface ThreadHandle {
  view: ThreadView;
  refresh(): void;
  showEarlier(): void;
}

const keyOf = (room: string, thread: ThreadName) => `${room} ${thread}`;
const openStores = new Map<string, Set<ThreadStore>>();

/** After your own send: reads the open thread now, if it is open. */
export function refreshThread(room: string, thread: ThreadName): void {
  openStores.get(keyOf(room, thread))?.forEach((store) => store.refresh());
}

/**
 * The open thread of `room`. `unread` sizes the first read and is only looked at then. A 401
 * signs the page out.
 */
export function useThread(room: string, thread: ThreadName, unread: number | null): ThreadHandle {
  const key = keyOf(room, thread);
  const open = useRef<{ key: string; store: ThreadStore } | null>(null);
  const latestUnread = useRef(unread);
  useLayoutEffect(() => {
    latestUnread.current = unread;
  });

  // The store is made as it is subscribed to, and closed as it is let go.
  const subscribe = useCallback(
    (listener: () => void) => {
      const wanted = (latestUnread.current ?? 0) + BEFORE_UNREAD;
      const firstLimit = Math.min(Math.max(wanted, FIRST_MIN), FIRST_MAX);
      const store = createThread({ room, thread, firstLimit }, DEPS);
      open.current = { key, store };
      const all = openStores.get(key) ?? new Set();
      openStores.set(key, all.add(store));
      const stop = store.subscribe(listener);
      return () => {
        stop();
        store.close();
        all.delete(store);
        if (all.size === 0) openStores.delete(key);
      };
    },
    [room, thread, key],
  );
  // By key, so one room's messages are never drawn for another, not even for one render.
  const read = () => (open.current?.key === key ? open.current.store.view() : NOT_READ);
  const view = useSyncExternalStore(subscribe, read, () => NOT_READ);

  const { dispatch } = useStore();
  useEffect(() => {
    if (view.isSignedOut) dispatch({ type: "auth", auth: "out" });
  }, [view.isSignedOut, dispatch]);

  const refresh = useCallback(() => open.current?.store.refresh(), []);
  const showEarlier = useCallback(() => open.current?.store.showEarlier(), []);
  return { view, refresh, showEarlier };
}
