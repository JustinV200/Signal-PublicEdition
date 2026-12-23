// KeyForge's page (ds5 5): whether the model is in place, which adapters and output CSVs exist,
// and a button that opens the tool's own window. `poll`: the frame re-reads the provider's
// `keyforge check` every 10 s.
import type { ToolPage } from "../..";
import type { AdvancedData, ListState } from "../../frame";
import { keyforgeTabWords } from "./keyforgeWords";
import { KeyforgeAdvanced } from "./KeyforgeAdvanced";
import { KeyforgeView } from "./KeyforgeView";
import { parseKeyforgeView } from "./parse";

export default {
  tool: "keyforge",
  name: "KeyForge",
  title: "Model and output",
  tabWords: (data) => {
    const view = parseKeyforgeView(data);
    return view ? keyforgeTabWords(view) : "";
  },
  View: KeyforgeView,
  Advanced: KeyforgeAdvanced,
  empty: {
    label: "No CSVs yet",
    line: "keyforge synth <file> writes one to tools/keyforge/output/.",
  },
  refresh: "poll",
} satisfies ToolPage<unknown, ListState, AdvancedData>;
