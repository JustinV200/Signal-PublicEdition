// The Whiteboard page (ds6 spec 2): what the projector shows, every saved board with the buttons
// that put one up, realign and calibrate, and the daemon's facts. `events`: the view reads only the shell's `board` slice, so a save Main makes appears at
// once and no CLI runs to read. The side form's settings are grouped by the page's layout
// (`settings/settingsLayout.ts`), not by file.
import { boardTabWords } from "../../../state";
import type { ToolPage } from "../..";
import type { AdvancedData, EventsData, ListState } from "../../frame";
import { BoardsView } from "./BoardsView";
import { WHITEBOARD_SETTINGS } from "./settings/settingsLayout";
import { WhiteboardAdvanced } from "./WhiteboardAdvanced";

export default {
  tool: "whiteboard",
  name: "Whiteboard",
  title: "Boards",
  tabWords: ({ app }) => (app.server ? boardTabWords(app.server.board) : ""),
  View: BoardsView,
  Advanced: WhiteboardAdvanced,
  empty: { label: "No saved boards", line: "Ask Main to save a board and it's listed here." },
  refresh: "events",
  settingsLayout: WHITEBOARD_SETTINGS,
} satisfies ToolPage<EventsData, ListState, AdvancedData>;
