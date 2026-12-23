// Which tabs a room or DM has (spec 3, 16). Pure.
import type { DmRow, RoomHead } from "../../../../api/rooms";
import type { RoomTabId } from "../nav";

/** `hasFiles`: a copy is left in a room that no longer shares files. */
export function shownTabs(
  head: Pick<RoomHead, "kind" | "mode">,
  dm: Pick<DmRow, "folder"> | null,
  hasFiles: boolean,
): RoomTabId[] {
  if (head.kind === "dm") {
    return dm?.folder ? ["chat", "files", "settings"] : ["chat", "settings"];
  }
  const { mode } = head;
  const tabs: (RoomTabId | false)[] = [
    "chat",
    mode !== "chat_only" && "agent",
    (mode === "full_trust" || hasFiles) && "files",
    (mode === "full_trust" || mode === "secure") && "code",
    "members",
    "settings",
  ];
  return tabs.filter((tab): tab is RoomTabId => tab !== false);
}
