// The Settings tab.
import type { RoomTab, RoomTabProps } from "../room/types";
import { SettingsPanel } from "./SettingsPanel";

/** Keyed by room, so no state passes from one room to another. */
const SettingsTab = (props: RoomTabProps) => <SettingsPanel key={props.room.id} {...props} />;

const Settings: RoomTab = { id: "settings", label: "Settings", Panel: SettingsTab };

export default Settings;
