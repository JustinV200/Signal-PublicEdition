// The New manager form's state, kept outside React so its text and an open start survive
// leaving Home (in memory only). The rule it holds: one press sends one POST, and after that the
// store only asks how it went. The request id belongs to the form's content, so pressing Start
// again on an unchanged form, when the first may still be alive, can't make a second manager.
import { UnauthorizedError } from "../../../api";
import type { DeniedReason, StartBody, StartOutcome, StartReply } from "../../../api";
import type { PrivateStartBody, PrivateStartOutcome } from "../../../api";

export interface Draft {
  repo: string;
  prompt: string;
  name: string;
  kind: StartBody["kind"];
  /** A private job: its local model and ticked tools; `kind` isn't used. */
  isPrivate?: boolean;
  model?: string;
  allow?: string[];
}

/** How the last press ended, when the form is free again. */
export type Notice =
  | { end: "denied"; reason: DeniedReason | null }
  | { end: "failed"; error: string }
  | { end: "unknown" }
  | { end: "refused"; words: string }
  | { end: "stopped" }
  /** A private start's reply was lost; pressing again is safe. */
  | { end: "lost" };

export type StartPhase =
  | { name: "form"; notice: Notice | null }
  | { name: "sending" }
  | { name: "checking"; last: "asking" | "unsure" }
  | { name: "started"; agent: string };

export interface StartView {
  isOpen: boolean;
  draft: Draft;
  phase: StartPhase;
}

export interface StartDeps {
  start: (body: StartBody) => Promise<StartOutcome>;
  result: (id: string) => Promise<StartOutcome>;
  startPrivate: (body: PrivateStartBody) => Promise<PrivateStartOutcome>;
  newId: () => string;
  /** Runs `run` after `ms`; returns the cancel. */
  setTimer: (run: () => void, ms: number) => () => void;
}

/** One press: what its calls need, so a later press or a Stop makes them stale. */
interface Press {
  turn: number;
  id: string;
  onSignedOut: () => void;
}

const EMPTY_DRAFT: Draft = { repo: "", prompt: "", name: "", kind: "code" };
/** While the daemon says the window is open. */
const ASK_MS = 1000;
/** After a `result` that told nothing, waiting longer each time. */
const MISSED_MS = [2000, 4000, 8000, 15000];

export class StartStore {
  private view: StartView = {
    isOpen: false,
    draft: EMPTY_DRAFT,
    phase: { name: "form", notice: null },
  };
  private listeners = new Set<() => void>();
  private turn = 0;
  /**
   * Each form content sent, with its request id, until that request is known to have ended. All
   * of them are kept: changing the form and changing it back must not make a new id.
   */
  private ids = new Map<string, string>();
  private cancelTimer = () => {};

  constructor(private readonly deps: StartDeps) {}

  /** The same object until the next change. */
  snapshot = (): StartView => this.view;

  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  toggle = (): void => this.set({ isOpen: !this.view.isOpen });

  /** Changes the form; ignored while a press is out. */
  edit = (patch: Partial<Draft>): void => {
    if (this.view.phase.name === "form") this.set({ draft: { ...this.view.draft, ...patch } });
  };

  startAnother = (): void => {
    if (this.view.phase.name === "started") this.free(null);
  };

  /** Frees the form. The window may still be open, so the id is kept for an unchanged form. */
  stopChecking = (): void => {
    const { name } = this.view.phase;
    if (name !== "sending" && name !== "checking") return;
    this.turn += 1;
    this.cancelTimer();
    this.free({ end: "stopped" });
  };

  /**
   * Sends the form, once. The phase changes before anything async, so a double click is one
   * press. The caller has checked the draft is complete.
   */
  press = (onSignedOut: () => void): void => {
    if (this.view.phase.name !== "form") return;
    const { draft } = this.view;
    if (draft.isPrivate) return this.pressPrivate(draft, onSignedOut);
    const body = this.bodyFor(draft);
    const press = { turn: ++this.turn, id: body.request, onSignedOut };
    this.set({ phase: { name: "sending" } });
    void this.send(body, press);
  };

  private bodyFor({ repo, prompt, name, kind }: Draft): StartBody {
    return this.withId({ repo, prompt, kind, ...(name.trim() ? { name } : {}) });
  }

  /** `content` under the request id it was given before, or a new one. */
  private withId<T extends object>(content: T): T & { request: string } {
    const key = JSON.stringify(content);
    const id = this.ids.get(key) ?? this.deps.newId();
    this.ids.set(key, id);
    return { request: id, ...content };
  }

  /** No window to wait for: one call says whether the job was made. */
  private pressPrivate(draft: Draft, onSignedOut: () => void): void {
    const { repo, prompt, name, model = "", allow = [] } = draft;
    const named = name.trim() ? { name } : {};
    const body = this.withId({ repo, prompt, model, allow, ...named });
    const press = { turn: ++this.turn, id: body.request, onSignedOut };
    this.set({ phase: { name: "sending" } });
    void this.sendPrivate(body, press);
  }

  private async sendPrivate(body: PrivateStartBody, press: Press): Promise<void> {
    const outcome = await this.call(() => this.deps.startPrivate(body), press);
    if (!outcome) return;
    if (outcome.kind === "refused") return this.free({ end: "refused", words: outcome.words });
    if (outcome.kind === "unsure") return this.free({ end: "lost" });
    this.forget(body.request);
    this.set({ draft: EMPTY_DRAFT, phase: { name: "started", agent: outcome.agent } });
  }

  private async send(body: StartBody, press: Press): Promise<void> {
    const outcome = await this.call(() => this.deps.start(body), press);
    if (!outcome) return;
    if (outcome.kind === "refused") return this.free({ end: "refused", words: outcome.words });
    // A lost reply: never sent again, only asked about, at once.
    if (outcome.kind === "unsure") {
      this.set({ phase: { name: "checking", last: "unsure" } });
      return this.ask(press, 0);
    }
    if (outcome.reply.state !== "asking") return this.finish(outcome.reply);
    this.wait(press, "asking", 0);
  }

  /** One `result` call; `misses` counts the ones in a row that told nothing. */
  private async ask(press: Press, misses: number): Promise<void> {
    const outcome = await this.call(() => this.deps.result(press.id), press);
    if (!outcome) return;
    // A refused `result` says nothing about whether the manager started.
    if (outcome.kind !== "reply") return this.wait(press, "unsure", misses + 1);
    if (outcome.reply.state === "asking") return this.wait(press, "asking", 0);
    this.finish(outcome.reply);
  }

  private wait(press: Press, last: "asking" | "unsure", misses: number): void {
    this.set({ phase: { name: "checking", last } });
    const ms = last === "asking" ? ASK_MS : MISSED_MS[Math.min(misses, MISSED_MS.length) - 1];
    this.cancelTimer = this.deps.setTimer(() => void this.ask(press, misses), ms);
  }

  /** The call's outcome, or null when this press is over: a late reply changes nothing. */
  private async call<T>(send: () => Promise<T>, press: Press): Promise<T | null> {
    try {
      const outcome = await send();
      return press.turn === this.turn ? outcome : null;
    } catch (error) {
      if (!(error instanceof UnauthorizedError)) throw error;
      if (press.turn !== this.turn) return null;
      this.free({ end: "stopped" });
      press.onSignedOut();
      return null;
    }
  }

  private finish(reply: StartReply): void {
    const { state, reason, agent, error } = reply;
    if (state === "unknown") return this.free({ end: "unknown" });
    // A definite ending: the next press of this content is a new request.
    this.forget(reply.request);
    if (state === "denied") return this.free({ end: "denied", reason });
    if (state === "failed") return this.free({ end: "failed", error });
    if (state === "started" && agent) {
      this.set({ draft: EMPTY_DRAFT, phase: { name: "started", agent } });
    }
  }

  private forget(request: string): void {
    for (const [content, id] of this.ids) if (id === request) this.ids.delete(content);
  }

  private free(notice: Notice | null): void {
    this.set({ phase: { name: "form", notice } });
  }

  private set(patch: Partial<StartView>): void {
    this.view = { ...this.view, ...patch };
    this.listeners.forEach((listener) => listener());
  }
}
