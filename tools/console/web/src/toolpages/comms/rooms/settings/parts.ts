// What the shell hands each settings section.
import type { RoomSkillsPart, SettingsPart } from "../../../../api/rooms";
import type { PartView } from "../../../../rooms";
import type { RoomTabProps } from "../room/types";

export interface SectionProps extends RoomTabProps {
  /** Read values with `knownOf` or `knownPart` (./form), never straight from `data`. */
  settings: PartView<SettingsPart>;
  skills: PartView<RoomSkillsPart>;
  /** The room's mode doesn't use this section: draw its take-back buttons only. */
  isIdle: boolean;
}
