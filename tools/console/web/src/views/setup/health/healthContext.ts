// What Copy context says about a health row: what the check found, its fix, and the commands and
// files that show more. The fix's command changes something, so it is told apart from the ones
// that only read.
import { look, signalCommand, STATE_NOTE, toolHealthLook } from "../../../context";
import type { ContextInfo, Fact } from "../../../context";
import type { HealthItem } from "./healthWords";

const TOOL_KEY = /^(?:tool|autostart)-([\w-]+)$/;
/** Tools without a folder of their own under tools/. */
const NO_FOLDER = new Set(["agents", "copytone"]);
const AUTOSTART = look("What starts by itself", signalCommand("setup", "autostart"));
const DOCTOR = look("The console's own checks", signalCommand("console", "doctor"));

/** A tool's folder and logs, where it has one. */
function toolFiles(tool: string): readonly Fact[] {
  if (NO_FOLDER.has(tool)) return [];
  return [
    ["The tool and its README", `tools/${tool}/`],
    ["Its logs, if it keeps any", `tools/${tool}/.state/`],
  ];
}

/** The row's context; `item.key` says whose check it is (`tool-mail`, `autostart-mail`, `console-web-build`). */
export function healthContext(item: HealthItem): ContextInfo {
  const tool = TOOL_KEY.exec(item.key)?.[1];
  const isBad = item.tone === "bad";
  return {
    what: `${isBad ? "A failed health check" : "A health check"} in Signal`,
    facts: [
      ["Checked", item.name],
      ["State", item.look.label],
      ["Suggested fix", item.fix],
      ["Command that fixes it. It changes something, so ask the owner first", item.command],
    ],
    said: [["What the check found", item.words]],
    look: tool ? [toolHealthLook(tool), AUTOSTART, DOCTOR] : [DOCTOR, toolHealthLook(null)],
    files: tool
      ? toolFiles(tool)
      : [
          ["The console's README, with what to do per problem", "tools/console/README.md"],
          ["The console's log", "tools/console/.state/server.log"],
          ["Voice's log", "tools/console/.state/hub.log"],
        ],
    notes: [STATE_NOTE],
  };
}
