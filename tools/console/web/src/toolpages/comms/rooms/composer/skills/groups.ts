// The two skill groups as the lists show them: the room's, then your own, with the line that
// says why the room has none to offer.
import type { CommandRow } from "../../../../../api";
import type { RoomHead, RoomSkillsPart } from "../../../../../api/rooms";
import { MODE_NAMES } from "../../../../../rooms";
import type { PartView } from "../../../../../rooms";
import { commandGroup } from "../../../../../shell/home/composer";
import type { MenuGroup, MenuItem } from "../../../../../shell/home/composer";
import { openTab } from "../../nav";
import { REVIEW_WORDS } from "./rows";

const ROOM_TITLE = "ROOM SKILLS · run on the room agent";
const YOUR_TITLE = "YOUR SKILLS · run on your Main, private to you";
const ROOM_TAG: MenuItem["tag"] = { shape: "square", word: "Room" };
const YOUR_TAG: MenuItem["tag"] = { shape: "disc", word: "Yours" };

/** Why the room group needs a line; undefined when its rows say it all. */
export function roomNote(room: RoomHead, part: PartView<RoomSkillsPart>): string | undefined {
  if (room.kind === "dm" || room.mode === "chat_only") return "No room agent in this room";
  if (room.mode !== "full_trust") return `No room skills in ${MODE_NAMES[room.mode]} rooms`;
  if (room.yourMode !== "full_trust") return "Opt in to Full trust to use room skills";
  const { data, error } = part;
  if (!data) return error ? "Couldn't check the room's skills" : undefined;
  if (!data.available) return data.reason ?? "Room skills are off here";
  if (data.unchecked.length > 0) return "Couldn't load every skill.";
  return data.skills.length === 0 ? "No room skills yet." : undefined;
}

export interface SkillLists {
  room: string;
  roomRows: CommandRow[];
  yourRows: CommandRow[];
  note: string | undefined;
}

const byName = (rows: CommandRow[]) => [...rows].sort((a, b) => a.name.localeCompare(b.name));

export function skillGroups(lists: SkillLists, query: string): MenuGroup[] {
  const { room, roomRows, yourRows, note } = lists;
  const roomNames = new Set(roomRows.map((row) => row.name));
  const shared = new Set(yourRows.map((row) => row.name).filter((name) => roomNames.has(name)));
  const group = (title: string, rows: CommandRow[], tag: MenuItem["tag"]) => {
    const found = commandGroup(title, byName(rows), query);
    // A name in both groups says which is which.
    const items = found.items.map((item) =>
      reviewable(shared.has(item.name) ? { ...item, tag } : item, room),
    );
    return { ...found, items };
  };
  return [
    // The line is about the whole list, so it goes once something is being looked for.
    { ...group(ROOM_TITLE, roomRows, ROOM_TAG), note: query ? undefined : note },
    group(YOUR_TITLE, yourRows, YOUR_TAG),
  ];
}

/** A skill waiting on approval is picked to open its review, never to run. */
function reviewable(item: MenuItem, room: string): MenuItem {
  const words = item.row?.source === "room" && REVIEW_WORDS.get(item.disabledReason ?? "");
  if (!words) return item;
  // Settings opens the named skill's review.
  const target = `skill:${item.row?.path?.slice("room:".length)}`;
  const run = () => openTab(room, "settings", target);
  return { ...item, disabledReason: null, act: { words, run } };
}
