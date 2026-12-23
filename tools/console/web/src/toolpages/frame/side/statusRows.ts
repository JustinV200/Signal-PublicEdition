// The Status panel's rows as data (ds3 frame spec 3.6): the tool's check row, its
// switches in words, Claude Code, Runs at logon, and Needs / Needed by. Pure, so
// each row's words are tested without a page.
import type { StatusData, ToolSwitchRow } from "../../../api";
import { toolItem } from "../../../views/setup";
import type { ToolPageState } from "../..";
import { autostartWords, claudeCodeWords } from "../data/factWords";
import { stampWords } from "../head/stampWords";

/** The check row as Settings > Tools words it (mark, state label, words, fix). */
export type CheckItem = ReturnType<typeof toolItem>;

/** One Status row: a name and its words, plus what only some rows have. */
export interface StatusRow {
  key: string;
  name: string;
  words: string;
  /** The check row's mark, label, fix and command; only the first row has one. */
  item?: CheckItem;
  /** The words end with a `Change in Settings > Tools` link. */
  hasLink?: boolean;
}

interface StatusRowsInput {
  tool: string;
  /** The tool's short name (its page's `name`). */
  name: string;
  state: ToolPageState;
  /** The tool's switch row from the store; null before it was read. */
  switchRow: ToolSwitchRow | null;
  /** Every tool's switch row, for `Needed by`. */
  allRows: readonly ToolSwitchRow[];
  /** The status read; null before the first one. */
  status: StatusData | null;
}

const onOff = (isOn: boolean) => (isOn ? "On" : "Off");

/** The Switches words (the link to Settings > Tools is added by the panel). */
function switchWords(state: ToolPageState, row: ToolSwitchRow | null): string {
  if (!state.setUp) return "only Set up: no switches until it's set up";
  const hasActive = row ? row.switches.includes("active") : true;
  const hasShowTab = row ? row.switches.includes("showTab") : true;
  // shortcut: a tool with no Active switch is sessions (contextmeter has no page); give the
  // sessions words. Upgrade when another page's tool has no Active switch.
  const active = hasActive
    ? `Active ${onOff(state.active)}`
    : "Active always on: it runs main and the managers";
  return hasShowTab ? `${active} · Show tab ${onOff(state.showTab)}` : active;
}

/** The check row with its local timestamps in the console's time form. */
const stamped = (item: CheckItem): CheckItem => ({ ...item, words: stampWords(item.words) });

/** The check row's own words before and after a read. */
function checkRow(name: string, status: StatusData | null): StatusRow {
  if (!status) return { key: "check", name, words: "checking…" };
  if (!status.row) return { key: "check", name, words: "setup doesn't list this tool" };
  return { key: "check", name, words: "", item: stamped(toolItem(status.row)) };
}

/** The rows, in the panel's order; Needs and Needed by only when non-empty. */
export function statusRows(input: StatusRowsInput): StatusRow[] {
  const { tool, name, state, switchRow, allRows, status } = input;
  const needs = switchRow?.needs ?? [];
  const neededBy = allRows.filter((row) => row.needs.includes(tool)).map((row) => row.name);
  return [
    checkRow(name, status),
    { key: "switches", name: "Switches", words: switchWords(state, switchRow), hasLink: true },
    {
      key: "claude",
      name: "Claude Code",
      words: claudeCodeWords(tool, status, status?.row ?? null),
    },
    { key: "logon", name: "Runs at logon", words: autostartWords(status) },
    ...(needs.length > 0 ? [{ key: "needs", name: "Needs", words: needs.join(", ") }] : []),
    ...(neededBy.length > 0
      ? [{ key: "neededBy", name: "Needed by", words: neededBy.join(", ") }]
      : []),
  ];
}
