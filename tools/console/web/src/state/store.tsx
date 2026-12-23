// React context for the console state: one reducer, one dispatch, one sender.
// `StoreProvider` also mounts the connection lifecycle.
import { createContext, useContext, useMemo, useReducer } from "react";
import type { Dispatch, ReactNode } from "react";
// Straight from sending.ts, not actions/index.ts: that index also exports
// usePendingActions, which imports this store (a cycle).
import { createSender } from "./actions/sending";
import type { Sender } from "./actions/sending";
import { reduce } from "./reducer";
import { startState } from "./start";
import type { AppState, StoreAction } from "./types";
import { useConnection } from "./useConnection";

interface StoreValue {
  state: AppState;
  dispatch: Dispatch<StoreAction>;
  sender: Sender;
}

const StoreContext = createContext<StoreValue | null>(null);

type StartAt = Parameters<typeof startState>[0];
const HOME: StartAt = { view: null, tool: null, agent: null };

interface StoreProviderProps {
  /** The `#k=` key taken from the URL before the first render, if any. */
  loginKey: string | null;
  /** The view, the setup wizard's tool and the agent the opening URL asked for. */
  startAt?: StartAt;
  children: ReactNode;
}

/** Provides the store to the tree and starts the session. */
export function StoreProvider({ loginKey, startAt = HOME, children }: StoreProviderProps) {
  const [state, dispatch] = useReducer(reduce, null, () => startState(startAt));
  const sender = useMemo(() => createSender(dispatch), [dispatch]);
  useConnection(state.auth, dispatch, loginKey, state.refreshTick);
  const value = useMemo(() => ({ state, dispatch, sender }), [state, dispatch, sender]);
  return <StoreContext.Provider value={value}>{children}</StoreContext.Provider>;
}

/** The store; throws outside a `StoreProvider`. */
export function useStore(): StoreValue {
  const value = useContext(StoreContext);
  if (!value) throw new Error("useStore outside StoreProvider");
  return value;
}
