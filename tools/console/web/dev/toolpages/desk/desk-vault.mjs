// Canned Vault data for the mock (mock-desk.mjs). Scenarios: normal (three logins: filled,
// refused and never filled), empty (no logins), no-vault (the view fails: store.json missing)
// and malformed (the view fails with the vault's own reason). There is no username, hint or
// secret anywhere in this data, as in the provider. `vaultLogins` hands the mock a mutable list
// that the add, edit, password and remove routes (desk-vault-actions.mjs) change in memory.
const MS_PER_MINUTE = 60_000;
const iso = (ms) => new Date(ms).toISOString();
const ago = (minutes) => iso(Date.now() - minutes * MS_PER_MINUTE);

const VAULT_DIR = "C:\\Users\\you\\AppData\\Local\\signal-vault";
const INIT_COMMAND = "uv run --project tools/vault --frozen --no-sync vault init";

/** The `view` part, or the failure's [error, fix, command] for the two error scenarios. */
export function vaultFailure(scenario) {
  if (scenario === "no-vault") {
    return [
      "no vault yet: store.json is missing",
      "Create the vault in your own terminal, never through Claude.",
      INIT_COMMAND,
    ];
  }
  if (scenario === "malformed") {
    return [
      "store.json is malformed (bad base64 in a credential)",
      "Restore a copy of store.json, or create the vault again in your own terminal.",
      "",
    ];
  }
  return null;
}

/** A fresh, changeable list of logins for a scenario: the normal four, or none for empty. */
export function vaultLogins(scenario) {
  if (scenario === "empty") return [];
  return [
    {
      id: "github",
      name: "GitHub",
      origins: ["github.com"],
      confirm: "never",
      last_fill: { at: ago(25), result: "filled", host: "github.com", is_auto: true },
    },
    {
      id: "work",
      name: "Work login",
      origins: ["login.example.com"],
      confirm: "always",
      last_fill: { at: ago(130), result: "filled", host: "login.example.com", is_auto: false },
    },
    {
      id: "northbank",
      name: "Northbank",
      origins: ["app.northbank.example.com"],
      confirm: "always",
      last_fill: {
        at: ago(300),
        result: "origin_mismatch",
        host: "northbank.example.com",
        is_auto: false,
      },
    },
    { id: "notion", name: "Notion", origins: ["notion.so"], confirm: "always", last_fill: null },
  ];
}

/** The `view` part for normal and empty, over the mock's current `logins`. */
export function vaultView(scenario, logins = vaultLogins(scenario)) {
  const isEmpty = scenario === "empty";
  return { logins, fills_today: isEmpty ? 0 : 2, refused_today: isEmpty ? 0 : 1 };
}

/** The `advanced` part. */
export function vaultAdvanced() {
  return {
    store: { path: `${VAULT_DIR}\\store.json`, modified: ago(3000) },
    audit: { path: `${VAULT_DIR}\\audit.jsonl`, lines: 57 },
    unlock: "hello",
    logins: 4,
    never_confirm: 1,
  };
}

/** The seeded Recent activity rows. */
export function vaultActivity() {
  return [
    ["filled", "GitHub on github.com · without the dialog (policy never)"],
    ["filled", "Work login on login.example.com · you allowed it"],
    ["refused", "Northbank: origin mismatch on northbank.example.com"],
    ["denied", "Work login on login.example.com · you denied it"],
    ["added", "added Notion"],
  ].map(([kind, text], index) => ({ at: ago((index + 1) * 40), kind, text }));
}
