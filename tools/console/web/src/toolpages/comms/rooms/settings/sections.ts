// Which sections a room's Settings has. Pure.
import type { RoomHead, RoomSkillsPart, SettingsPart, Standing } from "../../../../api/rooms";
import type { PartView } from "../../../../rooms";
import { knownOf, knownPart, mayBeOn } from "./form";

export type SectionId =
  "mode" | "agent" | "tools" | "skills" | "share" | "relay" | "relays" | "room" | "dm";

export interface ShownSection {
  id: SectionId;
  /** Outside its mode, but something in it isn't known to be off. */
  isIdle: boolean;
}

export const isOutOfRoom = (standing: Standing): boolean =>
  ["removed", "ended", "left"].includes(standing.state);

/** A section its mode doesn't use stays while it may still have something on. */
function byMode(id: SectionId, isUsed: boolean, mayHold: boolean): ShownSection[] {
  return isUsed || mayHold ? [{ id, isIdle: !isUsed }] : [];
}

export function shownSections(
  room: Pick<RoomHead, "kind" | "mode" | "standing">,
  settings: PartView<SettingsPart>,
  skills: PartView<RoomSkillsPart>,
): ShownSection[] {
  const always = (id: SectionId): ShownSection => ({ id, isIdle: false });
  if (isOutOfRoom(room.standing)) return [always("room")];
  if (room.kind === "dm") return [always("dm")];
  const access = knownOf(settings, "access");
  const runsAsks = mayBeOn(
    access,
    (a) => a.contribute === false || (a.contribute === null && a.contributing !== true),
  );
  const usesTools = mayBeOn(access, (a) => !a.fullAuto && a.toolPicks.length === 0);
  const approves = mayBeOn(
    knownPart(skills),
    (s) =>
      !s.autoApprove &&
      !s.unchecked.includes("skills") &&
      s.skills.every((skill) => skill.state === "not_approved"),
  );
  return [
    always("mode"),
    ...byMode("agent", room.mode !== "chat_only", runsAsks),
    ...byMode("tools", room.mode === "secure" || room.mode === "full_trust", usesTools),
    ...byMode("skills", room.mode === "full_trust", approves),
    always("share"),
    always("relay"),
    always("relays"),
    always("room"),
  ];
}
