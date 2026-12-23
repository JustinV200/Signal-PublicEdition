// Which time a message shows. Part of rooms/said.
import type { Iso, RoomMessage } from "../../api/rooms";

/** The time to show for a message: `placedAt ?? at`. Never used to order anything. */
export function shownAt(message: Pick<RoomMessage, "at" | "placedAt">): Iso {
  return message.placedAt ?? message.at;
}
