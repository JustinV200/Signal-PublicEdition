// The Rooms page (spec m4): the room list and the open
// room in the View, rooms-wide settings in the side column. `poll`: the frame re-reads the
// list every 10 s; the open room listens to the console's event stream.
import { parseListing } from "../../../api/rooms";
import { isDict } from "../../../api/toolpages";
import { roomsTabWords } from "../../../rooms";
import type { ToolPage } from "../..";
import type { AdvancedData, ListState } from "../../frame";
import { RoomsAdvanced } from "./RoomsAdvanced";
import { RoomsView } from "./RoomsView";
import SideSettings from "./settings/side";

export default {
  tool: "rooms",
  name: "Rooms",
  title: "Rooms",
  tabWords: (data) => (isDict(data) ? roomsTabWords(parseListing(data)) : ""),
  View: RoomsView,
  Advanced: RoomsAdvanced,
  SideSettings,
  empty: {
    label: "No rooms yet",
    line: "Make a room, or join one with a code someone gave you.",
  },
  refresh: "poll",
} satisfies ToolPage<unknown, ListState, AdvancedData>;
