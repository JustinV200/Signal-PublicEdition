// The Browser's page (ds5 3): the sites Claude may open and what still asks (edited here), what
// it saved and whether sign-ins are saved. `poll`: the frame re-reads the provider every 10 s.
import type { ToolPage } from "../..";
import type { AdvancedData, ListState } from "../../frame";
import { BrowserAdvanced } from "./BrowserAdvanced";
import { BrowserView } from "./BrowserView";
import { browserTabWords } from "./browserWords";
import { parseBrowserView } from "./parse";

export default {
  tool: "browser",
  name: "Browser",
  title: "Sites and downloads",
  tabWords: (data) => {
    const view = parseBrowserView(data);
    return view ? browserTabWords(view) : "";
  },
  View: BrowserView,
  Advanced: BrowserAdvanced,
  empty: {
    label: "No sites allowed",
    line: "Add sites under Site access on this page and Claude can open them. Nothing has been downloaded yet.",
  },
  refresh: "poll",
} satisfies ToolPage<unknown, ListState, AdvancedData>;
