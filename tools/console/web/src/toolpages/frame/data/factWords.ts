// Words for the facts the Status panel and the Advanced drawer both state, so the
// two always say the same thing: whether a tool is in Claude Code's config, its
// scheduled task (by name, with when it runs) and how its setup went.
import type { AutostartFacts, StatusData, ToolHealth } from "../../../api";

/** A tool's own reason for `nothing to add`, where its group's spec words it (desk, comms). */
const NOTHING_TO_ADD: Readonly<Record<string, string>> = {
  "mail-digest": "nothing to add · it runs its own locked-down Claude",
  jobhunt: "nothing to add (its run brings its own MCP config, mcp-jobs.json)",
  vault: "nothing to add (the browser loads it in-process; no server or hooks)",
};
const NOTHING_TO_ADD_DEFAULT = "nothing to add (no server or hooks)";

/** `mail server`, `browser and browser-docker servers`, `a, b and c servers`. */
function serverWords(names: readonly string[]): string {
  if (names.length === 1) return `${names[0]} server`;
  return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]} servers`;
}

/** `added · mail server, 2 hooks`, `not added`, or the tool's `nothing to add` words. */
export function claudeCodeWords(
  tool: string,
  status: StatusData | null,
  row: ToolHealth | null,
): string {
  if (!status) return "…";
  if (status.mcp.length === 0 && status.hooks.length === 0) {
    return NOTHING_TO_ADD[tool] ?? NOTHING_TO_ADD_DEFAULT;
  }
  if (!row) return "…";
  if (!row.wired) return "not added";
  const parts = [
    ...(status.mcp.length > 0 ? [serverWords(status.mcp)] : []),
    ...(status.hooks.length > 0
      ? [`${status.hooks.length} ${status.hooks.length === 1 ? "hook" : "hooks"}`]
      : []),
  ];
  return `added · ${parts.join(", ")}`;
}

/** A task's schedule (`daily 07:00`, `every 10 min`), else whether it runs now (a logon daemon). */
function whenWords(task: AutostartFacts): string {
  const when = task.when;
  if (when?.kind === "daily" && when.times.length > 0) return `daily ${when.times.join(", ")}`;
  if (when?.kind === "interval" && when.minutes !== null) return `every ${when.minutes} min`;
  return task.running ? "running" : "not running";
}

/**
 * `<state> · <task> · <when>`: `on · Signal mail digest · daily 07:00`,
 * `on · Signal rcs daemon · not running`, `missing · Signal job applications`,
 * `no scheduled task`, or why it couldn't be read.
 */
export function autostartWords(status: StatusData | null): string {
  if (!status) return "…";
  if (status.autostartError) return `couldn't read: ${status.autostartError}`;
  const task = status.autostart;
  if (!task) return "no scheduled task";
  const parts = [task.state, ...(task.name ? [task.name] : [])];
  // A missing task has no trigger to read and isn't running.
  if (task.state !== "missing") parts.push(whenWords(task));
  return parts.join(" · ");
}

const SETUP_WORDS: Readonly<Record<string, string>> = {
  done: "finished",
  skipped: "finished",
  started: "started, not finished",
  failed: "failed",
};

/** How the tool's setup went, in words (`finished`, `started, not finished`, `failed`). */
export function setupWords(row: ToolHealth | null): string {
  if (!row) return "…";
  return SETUP_WORDS[row.setupStatus] ?? "not set up";
}
