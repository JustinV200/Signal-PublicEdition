// The Vault's page (ds5 4): which logins the vault holds and when they were last used, without a
// secret ever reaching the page, and the way to add, edit and remove one (the vault's own window). `poll`: the frame re-reads the provider every 10 s.
import type { ToolPage } from "../..";
import type { AdvancedData, ListState } from "../../frame";
import { LoginsView } from "./LoginsView";
import { parseVaultView } from "./parse";
import { VaultAdvanced } from "./VaultAdvanced";
import { vaultTabWords } from "./vaultWords";

export default {
  tool: "vault",
  name: "Vault",
  title: "Logins",
  tabWords: (data) => {
    const view = parseVaultView(data);
    return view ? vaultTabWords(view) : "";
  },
  View: LoginsView,
  Advanced: VaultAdvanced,
  empty: {
    label: "No logins",
    line: "Add one with Add login above. You type its username and password in the vault's own window on this PC, never on this page.",
  },
  refresh: "poll",
} satisfies ToolPage<unknown, ListState, AdvancedData>;
