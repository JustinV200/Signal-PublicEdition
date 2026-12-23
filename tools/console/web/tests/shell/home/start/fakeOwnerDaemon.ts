// A pretend sessions daemon for the New manager store: one window at a time, at most one manager
// per request id, and calls that can be lost, late or refused. Also builds a store wired to it,
// with a timer the test fires by hand.
import { StartStore } from "../../../../src/shell/home/start/startStore";
import type { StartBody, StartOutcome, StartState } from "../../../../src/api";

/** What happens to one call. */
export type Fault =
  | "ok"
  | "lost_before" // never arrives
  | "lost_after" // arrives, reply lost
  | "late_call" // arrives when delivered
  | "late_reply"; // arrives now, reply when delivered

const LOST: StartOutcome = { kind: "unsure", words: "lost" };

export function fakeDaemon() {
  const requests = new Map<string, { state: StartState; content: string }>();
  const posts: StartBody[] = [];
  const asked: string[] = [];
  const managers: string[] = [];
  const late: (() => void)[] = [];
  let fault: Fault = "ok";

  function answer(id: string): StartOutcome {
    const state = requests.get(id)?.state ?? "unknown";
    const agent = state === "started" ? `s-${id}` : null;
    return { kind: "reply", reply: { request: id, state, reason: null, agent, error: "" } };
  }

  function open(body: StartBody): StartOutcome {
    const { request, ...content } = body;
    if (!requests.has(request)) {
      if ([...requests.values()].some((row) => row.state === "asking"))
        return { kind: "refused", words: "a window is already open" };
      requests.set(request, { state: "asking", content: JSON.stringify(content) });
    }
    return answer(request);
  }

  function deliver(arrive: () => StartOutcome): Promise<StartOutcome> {
    const how = fault;
    fault = "ok";
    if (how === "lost_before") return Promise.resolve(LOST);
    if (how === "late_call") return new Promise((resolve) => late.push(() => resolve(arrive())));
    const reply = arrive();
    if (how === "lost_after") return Promise.resolve(LOST);
    if (how === "late_reply") return new Promise((resolve) => late.push(() => resolve(reply)));
    return Promise.resolve(reply);
  }

  return {
    posts,
    asked,
    managers,
    requests,
    start: (body: StartBody) => {
      posts.push(body);
      return deliver(() => open(body));
    },
    result: (id: string) => {
      asked.push(id);
      return deliver(() => answer(id));
    },
    failNext: (next: Fault) => {
      fault = next;
    },
    deliverLate: () => late.shift()?.(),
    /** The owner's click (or the window timing out) on the open window. */
    end: (state: "started" | "denied" | "failed") => {
      for (const [id, row] of requests) {
        if (row.state !== "asking") continue;
        row.state = state;
        if (state === "started") managers.push(id);
      }
    },
    /** A restart forgets everything but the managers it made. */
    restart: () => {
      for (const [id, row] of requests) if (row.state !== "started") requests.delete(id);
    },
  };
}

/** Enough microtask turns for every answered call to run on; the fake never uses real time. */
export async function settle(): Promise<void> {
  for (let turn = 0; turn < 20; turn++) await null;
}

export function wiredStore() {
  const daemon = fakeDaemon();
  let timer: { run: () => void; ms: number } | null = null;
  let ids = 0;
  const store = new StartStore({
    start: daemon.start,
    result: daemon.result,
    startPrivate: () => Promise.resolve({ kind: "unsure" }),
    newId: () => `id${++ids}`,
    setTimer: (run, ms) => {
      const mine = { run, ms };
      timer = mine;
      return () => {
        if (timer === mine) timer = null;
      };
    },
  });
  return {
    store,
    daemon,
    waitMs: () => timer?.ms ?? null,
    tick: async () => {
      const due = timer;
      timer = null;
      due?.run();
      await settle();
    },
    press: async (onSignedOut: () => void = () => {}) => {
      store.press(onSignedOut);
      await settle();
    },
  };
}
