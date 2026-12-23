// What the mode allows, each line a mark and words (spec 6.2 item 2).
import type { ReactNode } from "react";
import type { RoomSummary } from "../../../../../api/rooms";
import { look } from "../../../../../rooms";
import { Mark } from "../../../../../ui";

type Allow = keyof RoomSummary["allows"];

const LINES: readonly (readonly [Allow, string, string])[] = [
  [
    "sharedFolder",
    "Shared folder: files sync to its own folder in ~/Signal Rooms",
    "No shared folder",
  ],
  ["roomSkills", "Room skills", "No room skills"],
  ["roomAgent", "Room agent", "No room agent"],
  ["requestsToYourMain", "Requests to your Main from members' agents", "No requests to your Main"],
  ["codeWipSharing", "Code work in progress shared", "No code work in progress shared"],
];

export function AllowsList({ allows }: { allows: RoomSummary["allows"] }): ReactNode {
  return (
    <ul className={look.plainList} aria-label="What the mode allows">
      {LINES.map(([name, yes, no]) => (
        <li key={name}>
          <Mark shape={allows[name] ? "check" : "cross"} /> {allows[name] ? yes : no}
        </li>
      ))}
      {allows.intents && !allows.codeWipSharing && (
        <li>
          <Mark shape="check" /> Code intents shared
        </li>
      )}
    </ul>
  );
}
