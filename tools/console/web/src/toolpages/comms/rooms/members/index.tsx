// Public entry point of the members folder: the Members tab.
import type { RoomTab, RoomTabProps } from "../room/types";
import { MembersPanel } from "./MembersPanel";

/** `1 to vote`: join requests you can still vote on; `? couldn't check` when they can't be read. */
function MembersWords({ room }: RoomTabProps) {
  // Never silent on a failed read: that would read as no votes waiting.
  if (room.requests === null) return "? couldn't check";
  const toVote = room.requests.filter((request) => request.youCanVote).length;
  return toVote > 0 ? `${toVote} to vote` : null;
}

const Members: RoomTab = {
  id: "members",
  label: "Members",
  Panel: MembersPanel,
  Words: MembersWords,
};

export default Members;
