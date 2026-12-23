// What the throttled-mode control is saving, kept outside React so a number that couldn't be
// saved survives a page switch (in memory only). One save runs at a time; presses made meanwhile
// go out together after it. A number that failed stays shown until it is saved or changed; the
// switch goes back to what the daemon says, since a switch showing "On" must mean on.
import { setThrottledMode, UnauthorizedError } from "../api";
import type { ThrottledChange, ThrottledMode } from "../api";

export interface SaverView {
  /** Chosen but not confirmed yet; empty when nothing is being saved. */
  pending: ThrottledChange;
  /** What the last save couldn't change, for Try again; null when it went well. */
  failed: ThrottledChange | null;
  /** Why it failed; "" when it didn't. */
  problem: string;
}

/** What a press tells the page. */
export interface SaverCalls {
  onSaved: (mode: ThrottledMode) => void;
  onSignedOut: () => void;
}

const SETTLED: SaverView = { pending: {}, failed: null, problem: "" };

/** One control's saves. */
export class ThrottledSaver {
  private view = SETTLED;
  private isSending = false;
  private readonly listeners = new Set<() => void>();

  constructor(private readonly save: (change: ThrottledChange) => Promise<ThrottledMode>) {}

  /** The current view (a new object on every change). */
  readonly read = (): SaverView => this.view;

  /** Calls `listener` on every change; returns the unsubscribe. */
  readonly subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };

  /** Takes a press (or Try again) and saves it, after any save already running. */
  async change(change: ThrottledChange, calls: SaverCalls): Promise<void> {
    // A number still unsaved goes along with the next press.
    const unsaved = this.view.failed?.agents;
    const kept = unsaved === undefined ? {} : { agents: unsaved };
    this.set({ pending: { ...kept, ...this.view.pending, ...change }, failed: null, problem: "" });
    if (this.isSending) return;
    this.isSending = true;
    try {
      while (Object.keys(this.view.pending).length > 0) await this.sendPending(calls);
    } finally {
      this.isSending = false;
    }
  }

  private async sendPending(calls: SaverCalls): Promise<void> {
    const sent = this.view.pending;
    try {
      const mode = await this.save(sent);
      // Before the pending values go, so the old ones never flash up in between.
      calls.onSaved(mode);
      if (this.view.pending === sent) this.set(SETTLED);
      else this.set({ ...SETTLED, pending: this.view.pending });
    } catch (failure) {
      if (failure instanceof UnauthorizedError) calls.onSignedOut();
      const problem = failure instanceof Error ? failure.message : String(failure);
      this.set({ pending: {}, failed: this.view.pending, problem });
    }
  }

  private set(view: SaverView): void {
    this.view = view;
    this.listeners.forEach((listener) => listener());
  }
}

/** The page's one saver: Home and the phone's Home show the same thing. */
export const throttledSaver = new ThrottledSaver(setThrottledMode);
