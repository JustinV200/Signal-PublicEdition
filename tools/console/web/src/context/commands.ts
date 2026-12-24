// The commands a Copy context offers: Signal's own command lines, written so they run from
// Signal's folder. Only ones that read belong here.

/** An id that is safe on a command line in any shell: no spaces, quotes or leading dash. */
const SAFE_ID = /^\w[\w.:-]*$/;

/**
 * A tool's command, e.g. `uv run --project tools/sessions --frozen --no-sync sessions list`.
 *
 * @param ids The ids among `args`; an unsafe one gives null, so the command is left out.
 */
export function signalCommand(tool: string, args: string, ...ids: string[]): string | null {
  if (!ids.every((id) => SAFE_ID.test(id))) return null;
  const command = [args, ...ids].join(" ");
  return `uv run --project tools/${tool} --frozen --no-sync ${tool} ${command}`;
}

/** A labelled command for `look`; null when it can't be written safely. */
export function look(label: string, command: string | null): readonly [string, string] | null {
  return command === null ? null : [label, command];
}

/** The live check of one tool, or of every tool (plain `setup status` only knows how far setup got). */
export function toolHealthLook(tool: string | null): readonly [string, string] | null {
  return tool === null
    ? look("How each tool is doing", signalCommand("setup", "status --json"))
    : look("How the tool is doing", signalCommand("setup", "status --json --only", tool));
}

/** Said with any file in a `.state` folder. */
export const STATE_NOTE =
  "Agents that Signal runs can't read its .state folders. A normal Claude Code session, or the owner, can.";
