// What Copy context says about a schedule, or about a source that couldn't be read: when it runs,
// how the last run went, and the commands and files that show more. An agent's wait holds that
// agent's own words, and the agent may be a private job, so a wait's text has none of them.
import { look, signalCommand, STATE_NOTE, toolHealthLook } from "../../../../context";
import type { ContextInfo, Fact } from "../../../../context";
import { actionWords } from "../data/actionWords";
import { RESULT_LOOK, STATE_LOOK } from "../data/rowWords";
import type { ErrorRow, ScheduleRow, SourceKind } from "../data/types";

/** Runs that `scheduler history` prints. */
const HISTORY_RUNS = 20;
const WAIT_NOTE =
  "The agent's own words were left out, because it may be a private job. Ask the owner before you look them up.";
const CHANGE_NOTE = "To change it, the owner uses the console's Scheduler page.";

const asId = (id: string) => id;
/** Who made it, for a reader who isn't the owner. */
const makerWords = (createdBy: string) =>
  createdBy === "page" ? "the owner, on this page" : createdBy;
const CHECK = look("Whether the scheduler runs", signalCommand("scheduler", "check"));
const LIST = look("Every schedule", signalCommand("scheduler", "list"));
const SCHEDULER_FILES: readonly Fact[] = [
  ["Every run", "tools/scheduler/.state/history.jsonl"],
  ["What allowed commands printed", "tools/scheduler/.state/command-logs/"],
  ["The scheduler's log", "tools/scheduler/.state/daemon.log"],
];
const SESSIONS_LOG: Fact = ["The log of what runs the agents", "tools/sessions/.state/daemon.log"];
const AUTOSTART = look("What starts by itself", signalCommand("setup", "autostart"));

/** Where the operating system keeps a setup task's own history. */
function osHistory(row: ScheduleRow, platform: "windows" | "linux") {
  if (platform === "linux" && row.isLogon) {
    return look("Signal's services", "systemctl --user list-units --all 'signal*'");
  }
  return platform === "linux"
    ? look("Signal's timers and when they ran", "systemctl --user list-timers --all 'signal*'")
    : look(
        "Signal's tasks and their last result (PowerShell)",
        "Get-ScheduledTask 'Signal*' | Get-ScheduledTaskInfo",
      );
}

/** The commands that show more about `row`. */
function lookFor(row: ScheduleRow, platform: "windows" | "linux"): ContextInfo["look"] {
  if (row.source === "agent") return [CHECK];
  if (row.itemId === null) {
    return [toolHealthLook(row.tool), AUTOSTART, osHistory(row, platform)];
  }
  return [
    look("All of it, with its next runs", signalCommand("scheduler", "show", row.itemId)),
    look(
      "Its runs",
      signalCommand("scheduler", `history --limit ${HISTORY_RUNS} --item`, row.itemId),
    ),
    LIST,
    CHECK,
  ];
}

/** A tool's own folder, for a tool's or setup's row. */
const toolFiles = (tool: string | null): readonly Fact[] =>
  tool ? [["The tool and its README", `tools/${tool}/`]] : [];

/**
 * A row's context.
 *
 * @param failed Why the last click on the row (Run now, Pause...) didn't work; none when it did.
 */
export function scheduleContext(
  row: ScheduleRow,
  platform: "windows" | "linux",
  failed?: string,
): ContextInfo {
  const isWait = row.source === "agent";
  const last = row.lastRun;
  const facts: Fact[] = [
    [
      "Kind",
      {
        scheduler: "schedule",
        agent: "an agent's wait",
        tool: "a tool's own schedule",
        setup: "a task that setup made",
      }[row.source],
    ],
    ["Id", row.id],
    ["Agent", row.agent],
    ["Tool", row.tool],
    ["State", STATE_LOOK[row.state].word],
    ["Next run", row.nextRun],
    ["Last run", last?.at],
    ["How it went", last?.result ? RESULT_LOOK[last.result].word : null],
  ];
  const thing = isWait ? "An agent's wait in Signal" : "A schedule in Signal";
  const what = last?.result === "failed" ? `${thing} whose last run failed` : thing;
  if (isWait) return { what, facts, look: lookFor(row, platform), notes: [WAIT_NOTE] };
  return {
    what,
    facts,
    said: [
      ["Name", row.name],
      ["Runs", row.triggerWords],
      ["Does", row.item && actionWords(row.item.action, asId)],
      ["Made by", row.item && makerWords(row.item.createdBy)],
      ["Changed outside Signal", row.changedOutside],
      ["What the last run said", last?.reason],
    ],
    log: failed,
    look: lookFor(row, platform),
    files: row.itemId === null ? toolFiles(row.tool) : SCHEDULER_FILES,
    notes: row.itemId === null ? [CHANGE_NOTE] : [CHANGE_NOTE, STATE_NOTE],
  };
}

/** Where to look when a source can't be read: its own commands and log. */
const SOURCE_HELP: Record<SourceKind, Pick<ContextInfo, "look" | "files">> = {
  scheduler: { look: [CHECK, LIST], files: SCHEDULER_FILES },
  agent: { look: [CHECK], files: [SESSIONS_LOG] },
  tool: { look: [toolHealthLook(null)] },
  setup: { look: [toolHealthLook(null), AUTOSTART] },
};

/** The context of a source that couldn't be read. */
export function sourceErrorContext(row: ErrorRow): ContextInfo {
  const help = SOURCE_HELP[row.source];
  return {
    what: "Schedules that Signal couldn't read",
    facts: [["From", row.sourceLabel]],
    log: row.error,
    ...help,
    notes: help.files ? [STATE_NOTE] : [],
  };
}
