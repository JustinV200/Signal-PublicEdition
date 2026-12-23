// What a `/name` in a room's box means: the picked row, or the one thing with that name. It
// never falls back to plain text: the daemon would hand a mistyped command to the agent.
import type { CommandRow } from "../../../../../api";
import type { ComposerMessage } from "../../../../../shell/home/composer";
import type { RoomSource } from "../parts";

type CommandMessage = Extract<ComposerMessage, { kind: "command" }>;

/** A room command wins its name; skills are asked only when no command has it. */
function findNamed(name: string, commands: RoomSource, skills: RoomSource) {
  const own = commands.find(name);
  return own && own.length === 0 ? skills.find(name) : own;
}

/** @returns the row to run, or the words that say why nothing was sent. */
export function resolve(
  message: CommandMessage,
  commands: RoomSource,
  skills: RoomSource,
): { row: CommandRow } | { words: string } {
  const { name } = message;
  let { row } = message;
  if (!row) {
    const found = findNamed(name, commands, skills);
    if (found?.length === 0) {
      return {
        words: `/${name} isn't a command or skill here, so nothing was sent. To say it as a message, start with another word.`,
      };
    }
    if (!found || found.length > 1) {
      return {
        words: `Couldn't tell which /${name} you mean, so nothing was sent. Open Skills and pick it.`,
      };
    }
    row = found[0].row;
  }
  // The "which one?" buttons can hand over a row that is off.
  if (!row.supported) {
    return { words: `/${name}: ${row.reason || "Can't run here"}. Nothing was sent.` };
  }
  return { row };
}
