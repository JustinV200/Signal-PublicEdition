// Every sentence of the subagent transcript view, in one place (pure, so the words are testable).

/** The chip after the title, as the tree's subagent rows say it. */
export const READ_ONLY_CHIP = "subagent · read-only";

export const LOADING_WORDS = "Reading the transcript…";
export const MISSING_WORDS = "No transcript yet. It shows once the subagent writes its first step.";
export const LIVE_WORDS = "live · updates every 2 s";
export const FINISHED_WORDS = "finished";

/** The label before each kind of entry. */
export const ENTRY_LABELS = {
  prompt: "Prompt",
  text: "Said",
  finalReport: "Final report",
} as const;

/** The failure line while the view keeps retrying (`isRunning`), or asks for a button press. */
export function errorWords(reason: string, isRunning: boolean): string {
  const base = `Couldn't read the transcript: ${reason.replace(/\.+$/, "")}.`;
  return isRunning ? `${base} Retrying.` : base;
}

/** `Tool call · Read`. */
export function toolCallLabel(name: string): string {
  return name ? `Tool call · ${name}` : "Tool call";
}

/** A result's lines, counted for its summary: an empty result is 0 lines. */
export function lineCount(text: string): number {
  return text === "" ? 0 : text.split("\n").length;
}

/** `Result · 12 lines`, `Result · error · 1 line`. */
export function resultSummary(text: string, isError: boolean): string {
  const count = lineCount(text);
  return `Result${isError ? " · error" : ""} · ${count} ${count === 1 ? "line" : "lines"}`;
}

/** The foot's sentence: a subagent takes no messages. */
export function readOnlyWords(managerName: string): string {
  return `Read-only. You can't message a subagent; message ${managerName} instead.`;
}

export const GONE_WORDS = "This subagent is gone: its manager was closed.";

/** The head's `of <manager>` words. */
export function ofManagerWords(managerName: string): string {
  return `of ${managerName}`;
}

/** `3 new steps`, `1 new step`: what the hidden status line says while the reader is scrolled up. */
export function newStepsWords(count: number): string {
  return `${count} new ${count === 1 ? "step" : "steps"}`;
}
