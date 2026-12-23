// The tool picks: the rows to tick, whether adding some opens the desktop dialog, and what is
// still on after a removal. Pure; the server decides what is allowed.
import type { RoomAccess, RoomTools } from "../../../../../api/rooms";

export const MAX_PICKS = 64;
export const NO_TOOLS = "No tools: members' agents can't use anything on this PC.";

/** Picks that stay in the room folder or take no address (rooms/power/paths.py). */
const QUIET = new Set(["Read", "Glob", "Grep", "Write", "Edit", "WebSearch"]);
/** The strongest built-ins, listed first, each with what it can do. */
const WARNINGS: Record<string, string> = {
  Shell: "Shell can reach anything on this PC, not only the room folder",
  Agent: "Agent can start more agents on this PC",
};
const GONE = "not on this PC any more";

export interface PickRow {
  /** What is saved. */
  pick: string;
  label: string;
  note: string | null;
}

const serverPick = (server: string) => `mcp__${server}__*`;
const serverOf = (pick: string) => (pick.startsWith("mcp__") ? (pick.split("__")[1] ?? "") : null);

/** Whether a set holding only these opens no dialog. */
export const isQuiet = (picks: readonly string[]): boolean => picks.every((p) => QUIET.has(p));

function savedRow(pick: string, tools: RoomTools | null): PickRow {
  const server = serverOf(pick);
  const isWhole = server !== null && pick === serverPick(server);
  const label = isWhole ? `${server}: every tool it has, and any added later` : pick;
  // One tool of a server this PC has is its own row, with nothing to add.
  const isHere = server !== null && !isWhole && tools?.servers.includes(server);
  return { pick, label, note: tools === null || isHere ? null : GONE };
}

/**
 * The rows: this PC's built-in tools (Shell and Agent first) and servers, then every held pick
 * that isn't one of them. With no tool list (`tools` null), only the held picks.
 */
export function pickRows(tools: RoomTools | null, held: readonly string[]): PickRow[] {
  const builtins = [...(tools?.builtin ?? [])].sort(
    (a, b) => Number(b in WARNINGS) - Number(a in WARNINGS),
  );
  const listed: PickRow[] = [
    ...builtins.map((name) => ({ pick: name, label: name, note: WARNINGS[name] ?? null })),
    ...(tools?.servers ?? []).map((server) => ({
      pick: serverPick(server),
      label: `${server}: every tool it has, and any added later`,
      note: null,
    })),
  ];
  const known = new Set(listed.map((row) => row.pick));
  return [...listed, ...held.filter((p) => !known.has(p)).map((p) => savedRow(p, tools))];
}

export interface StillOn {
  /** Drawn with `!`; the rest with a check. */
  isWarning: boolean;
  words: string;
}

/** What the reply to a removal says can still be used; never "can't" while it can. */
export function stillOn(
  access: Pick<RoomAccess, "toolPicks" | "fullAuto">,
  removed: readonly string[],
): StillOn[] {
  if (access.fullAuto) {
    const words = "Saved, but room full auto is on, so every tool can still be used.";
    return [{ isWarning: true, words }];
  }
  const servers = new Set(
    removed
      .map((pick) => ({ pick, server: serverOf(pick) }))
      .filter(({ pick, server }) => server !== null && pick !== serverPick(server))
      .map(({ server }) => server as string)
      .filter((server) => access.toolPicks.includes(serverPick(server))),
  );
  if (servers.size > 0) {
    return [...servers].map((server) => ({
      isWarning: true,
      words: `Removed, but every tool of ${server} is still allowed, so it can still be used.`,
    }));
  }
  return access.toolPicks.length === 0 ? [{ isWarning: false, words: NO_TOOLS }] : [];
}
