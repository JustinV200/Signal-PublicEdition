// The Fleet page: the owner's own devices (this PC, other PCs, phones) with online or offline and
// when each was last seen, and which phones are paired with this console. Read only. `poll`: the
// frame re-reads `fleet devices --json` and the phone files every 10 s (the server keeps the
// Tailscale read to once a minute).
import type { ToolPage } from "../..";
import type { AdvancedData, ListState } from "../../frame";
import { FleetView } from "./FleetView";
import { fleetTabWords } from "./fleetWords";
import { parseFleetView } from "./parse";

export default {
  tool: "fleet",
  name: "Fleet",
  title: "Your devices",
  tabWords: (data) => fleetTabWords(parseFleetView(data)),
  View: FleetView,
  empty: {
    label: "No devices read yet",
    line: "Install Tailscale and sign in; your devices show up here.",
  },
  refresh: "poll",
} satisfies ToolPage<unknown, ListState, AdvancedData>;
