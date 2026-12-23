// What each list shows, as pure data: the Skills listbox, the `/` menu's two
// groups and the `/model` list, plus the selection moves over them. The popover
// only draws these; nothing here touches the DOM.
import type { AgentNode, CommandRow } from "../../../../api";
import { liveStateReason } from "./agentGreys";
import { matchRank } from "./rank";
import { sourceLook } from "../../../../skills";
import type { SourceLook } from "../../../../skills";

export type MenuKind = "skills" | "slash" | "models";

export interface MenuItem {
  /** Unique in the list: `${kind}:${name}:${path ?? ""}`. */
  key: string;
  kind: "skill" | "command" | "model";
  /** Without the slash. */
  name: string;
  /** "current" for the model in use, "" for other models. */
  description: string;
  /** The skill's one-sentence explanation; "" for commands and models. */
  summary: string;
  /** True when `summary` is the description's first sentence (the row says so). */
  summaryFromDescription: boolean;
  disabledReason: string | null;
  /** Only on skills whose name is in more than one place. */
  tag: SourceLook | null;
  /** 0 for lists without ranking. */
  rank: number;
  /** Null for models. */
  row: CommandRow | null;
  /** Picking runs this instead of filling the box; `words` shows at the row's end. */
  act?: { words: string; run(): void };
}

export interface MenuGroup {
  title: string | null;
  items: MenuItem[];
  /** One greyed line in place of rows, e.g. why a group is empty. */
  note?: string;
}

const CURRENT_WORD = "current";
const CANT_RUN_REASON = "can't run here";

function rowItem(row: CommandRow, rank: number, live: string | null): MenuItem {
  const isSkill = row.kind === "skill";
  return {
    key: `${isSkill ? "skill" : "command"}:${row.name}:${row.path ?? ""}`,
    kind: isSkill ? "skill" : "command",
    name: row.name,
    description: row.description,
    summary: row.summary,
    summaryFromDescription: row.summaryFromDescription,
    disabledReason: row.supported ? live : row.reason || CANT_RUN_REASON,
    tag: isSkill && !row.unique && row.source !== null ? sourceLook(row.source) : null,
    rank,
    row,
  };
}

/** Skill rows by name, then source word, so same-named skills sit together. */
function skillRows(rows: CommandRow[]): CommandRow[] {
  return rows
    .filter((row) => row.kind === "skill")
    .sort((a, b) => a.name.localeCompare(b.name) || (a.source ?? "").localeCompare(b.source ?? ""));
}

/** The SKILLS heading while a manager is shown: a skill always goes to Main, which hands it on (plan D7). */
export const HANDED_ON_TITLE = "SKILLS · sent to Main to hand to a manager";

/** Whether `agent` is a manager (or adopted): only then does a skill not go to the agent shown. */
function isHandedOn(agent: AgentNode | null): boolean {
  return agent !== null && agent.role !== "main";
}

/** The Skills button's list: one group, every skill; headed with where they go while a manager is shown. */
export function skillsGroups(rows: CommandRow[], agent: AgentNode | null = null): MenuGroup[] {
  return [
    {
      title: isHandedOn(agent) ? HANDED_ON_TITLE : null,
      items: skillRows(rows).map((row) => rowItem(row, 0, null)),
    },
  ];
}

/** Keeps the matching rows and orders them by rank; ties keep their order (the sort is stable). */
function ranked(
  rows: CommandRow[],
  query: string,
  live: (row: CommandRow) => string | null,
): MenuItem[] {
  const items: MenuItem[] = [];
  for (const row of rows) {
    const rank = matchRank(row.name, row.description, query);
    if (rank !== null) items.push(rowItem(row, rank, live(row)));
  }
  return items.sort((a, b) => a.rank - b.rank);
}

/** A group of the given rows filtered and ranked by `query`, greyed by each row's own support. */
export function commandGroup(title: string, rows: CommandRow[], query: string): MenuGroup {
  return { title, items: ranked(rows, query, () => null) };
}

/** The `/` menu: SKILLS then COMMANDS · <agent>, filtered and ranked by the typed query. */
export function slashGroups(
  rows: CommandRow[],
  query: string,
  agent: AgentNode | null,
  label: string,
): MenuGroup[] {
  const live = (row: CommandRow) => liveStateReason(row, agent, label);
  const commands = rows.filter((row) => row.kind !== "skill");
  const groups = [
    {
      title: isHandedOn(agent) ? HANDED_ON_TITLE : "SKILLS",
      items: ranked(skillRows(rows), query, live),
    },
    { title: `COMMANDS · ${label}`, items: ranked(commands, query, live) },
  ];
  return groups.filter((group) => group.items.length > 0);
}

/** The alias the agent's model equals, else the first alias it contains (claude-opus-5-5 holds opus). */
function currentAlias(models: string[], current: string | null): string | null {
  if (!current) return null;
  return models.find((m) => m === current) ?? models.find((m) => current.includes(m)) ?? null;
}

/** The `/model` list: the console's model aliases whose name starts with the query. */
export function modelGroups(models: string[], current: string | null, query: string): MenuGroup[] {
  const inUse = currentAlias(models, current);
  const items = models
    .filter((name) => name.toLowerCase().startsWith(query.toLowerCase()))
    .map((name): MenuItem => ({
      key: `model:${name}:`,
      kind: "model",
      name,
      description: name === inUse ? CURRENT_WORD : "",
      summary: "",
      summaryFromDescription: false,
      disabledReason: null,
      tag: null,
      rank: 0,
      row: null,
    }));
  return items.length ? [{ title: null, items }] : [];
}

function enabledItems(groups: MenuGroup[]): MenuItem[] {
  return groups.flatMap((group) => group.items).filter((item) => item.disabledReason === null);
}

/** The keys Up / Down and Enter can land on, in order (greyed rows are skipped). */
export function pickableKeys(groups: MenuGroup[]): string[] {
  return enabledItems(groups).map((item) => item.key);
}

/**
 * The best match: the lowest rank among enabled rows; the first wins a tie (Skills come first).
 * Null when a greyed row matches better (`/context` typed in full while it can't run), so
 * Enter can't pick a weaker match such as `/compact` by its description.
 */
export function bestKey(groups: MenuGroup[]): string | null {
  let best: MenuItem | null = null;
  for (const item of enabledItems(groups)) if (!best || item.rank < best.rank) best = item;
  const all = groups.flatMap((group) => group.items);
  const isBeaten = all.some(
    (item) => item.disabledReason !== null && best !== null && item.rank < best.rank,
  );
  return isBeaten ? null : (best?.key ?? null);
}

/** The greyed row the typed `/name` names exactly (any case); null when none. */
export function greyedNamed(groups: MenuGroup[], query: string): MenuItem | null {
  const wanted = query.toLowerCase();
  const all = groups.flatMap((group) => group.items);
  return (
    all.find((item) => item.disabledReason !== null && item.name.toLowerCase() === wanted) ?? null
  );
}

/** One step through `keys`, stopping at the ends; the first key when `current` isn't in them. */
export function moveKey(keys: string[], current: string | null, step: 1 | -1): string | null {
  const at = current === null ? -1 : keys.indexOf(current);
  if (at < 0) return keys[0] ?? null;
  return keys[Math.min(keys.length - 1, Math.max(0, at + step))] ?? null;
}

/** The first enabled row whose name starts with the letter (the Skills listbox's type-to-jump). */
export function jumpKey(groups: MenuGroup[], letter: string): string | null {
  const wanted = letter.toLowerCase();
  const found = enabledItems(groups).find((item) => item.name.toLowerCase().startsWith(wanted));
  return found?.key ?? null;
}
