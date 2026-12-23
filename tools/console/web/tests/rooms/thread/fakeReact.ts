// Just enough of React's hooks to run one hook in node, where there is no DOM to render into.
// A test file swaps it in with `vi.mock("react", () => import("./fakeReact"))`. Effects run when
// their deps change, after the render that changed them, as React runs them.

type Cleanup = (() => void) | void;
interface Effect {
  deps?: readonly unknown[];
  run?: () => Cleanup;
  cleanup?: Cleanup;
}

let slots: unknown[] = [];
let at = 0;
let due: Effect[] = [];

const isSame = (a?: readonly unknown[], b?: readonly unknown[]) =>
  a !== undefined && b !== undefined && a.every((one, i) => Object.is(one, b[i]));

function slot<T>(make: () => T): T {
  const i = at++;
  if (!(i in slots)) slots[i] = make();
  return slots[i] as T;
}

export function useState<T>(initial: T) {
  const held = slot(() => ({ value: initial }));
  const set = (next: T | ((value: T) => T)) => {
    held.value = typeof next === "function" ? (next as (value: T) => T)(held.value) : next;
  };
  return [held.value, set] as const;
}

export const useRef = <T>(initial: T) => slot(() => ({ current: initial }));

export function useCallback<T>(made: T, deps: readonly unknown[]): T {
  const held = slot(() => ({ made, deps }));
  if (!isSame(held.deps, deps)) Object.assign(held, { made, deps });
  return held.made;
}

export function useLayoutEffect(run: () => Cleanup, deps?: readonly unknown[]): void {
  const held = slot<Effect>(() => ({}));
  if (isSame(held.deps, deps)) return;
  Object.assign(held, { deps, run });
  due.push(held);
}
export const useEffect = useLayoutEffect;

/** Mounts a hook. Each call of the returned function is one render; it returns the hook's value. */
export function mountHook<T>(hook: () => T): () => T {
  slots = [];
  return () => {
    at = 0;
    const value = hook();
    const running = due;
    due = [];
    for (const effect of running) {
      effect.cleanup?.();
      effect.cleanup = effect.run?.();
    }
    return value;
  };
}
