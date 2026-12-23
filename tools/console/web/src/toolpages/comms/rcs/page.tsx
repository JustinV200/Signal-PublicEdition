// The rcs tool's page, named Texts (ds4 comms spec 4): is the phone paired and syncing, and which
// conversations have unread texts. `poll`: the frame re-reads the provider's view every 10 s;
// the provider re-reads gmcli at most once a minute. The owner channel is never shown.
import type { ToolPage } from "../..";
import type { AdvancedData, ListState } from "../../frame";
import { parseTexts } from "./parse";
import { textsTabWords } from "./textsWords";
import { TextsAdvanced } from "./TextsAdvanced";
import { TextsView } from "./TextsView";

export default {
  tool: "rcs",
  name: "Texts",
  title: "Conversations",
  tabWords: (data) => textsTabWords(parseTexts(data)),
  View: TextsView,
  Advanced: TextsAdvanced,
  empty: {
    label: "No conversations",
    line: "Texts synced from your phone show here. The owner channel (your self-chat) never does.",
  },
  refresh: "poll",
} satisfies ToolPage<unknown, ListState, AdvancedData>;
