// The Vault Advanced block (ds5 4): where the store and the audit log are, how it unlocks, how
// many logins fill without the dialog, and the owner's terminal commands with Copy. The page
// never runs a command (its buttons open the vault's own window instead). Text only; no value from the store beyond the provider's counts.
import { useMemo } from "react";
import type { AdvancedData } from "../../frame";
import styles from "../desk.module.css";
import { PathRow, whenWords } from "../shared";
import { parseVaultAdvanced } from "./parse";
import type { VaultAdvancedData as Extra } from "./parse";

/** Label and command. */
const COMMANDS: readonly (readonly [string, string])[] = [
  [
    "Add a login",
    "uv run --project tools/vault vault add <id> --name <Name> --origin https://<site>",
  ],
  ["Remove one", "uv run --project tools/vault vault remove <id>"],
  ["Change its policy", "uv run --project tools/vault vault policy <id> --confirm always"],
];
const OWNER_NOTE =
  "The same from your own terminal: run these yourself in Windows Terminal or PowerShell, never through Claude. They refuse a non-interactive terminal. The page never runs them; its buttons open the vault's own window instead.";
const EXCLUDES =
  "Never store email, SSO, financial, password-manager, DNS or cloud, government or health, admin or recovery accounts here";
const UNLOCK_WORDS: Record<string, string> = { hello: "Windows Hello", passphrase: "passphrase" };

function policyLine(extra: Extra): string {
  const gate = extra.unlock === "hello" ? "; Windows Hello still gates it" : "";
  return `${extra.neverConfirm} of ${extra.logins} logins fills without the Allow dialog (confirm never)${gate}`;
}

/** The block. */
export function VaultAdvanced({ data }: { data: AdvancedData }) {
  const extra = useMemo(() => parseVaultAdvanced(data.extra), [data.extra]);
  if (!extra) return null;
  const lines = extra.audit.lines;
  return (
    <div className={styles.advanced}>
      <section className={styles.block}>
        <h3 className={styles.subhead}>Files and unlock</h3>
        <dl className={styles.facts}>
          <PathRow label="Store" path={extra.store.path} extra={whenWords(extra.store.modified)} />
          <PathRow
            label="Audit log"
            path={extra.audit.path}
            extra={lines === null ? "" : `${lines.toLocaleString("en-US")} lines`}
          />
          <dt>Unlock</dt>
          <dd>{(extra.unlock && UNLOCK_WORDS[extra.unlock]) ?? "unknown"}</dd>
          <dt>Policy</dt>
          <dd>{policyLine(extra)}</dd>
        </dl>
      </section>
      <section className={styles.block}>
        <h3 className={styles.subhead}>Owner commands</h3>
        <p className={styles.quiet}>{OWNER_NOTE}</p>
        <dl className={styles.facts}>
          {COMMANDS.map(([label, text]) => (
            <PathRow key={label} label={label} path={text} />
          ))}
        </dl>
        <p className={styles.quiet}>{EXCLUDES}</p>
      </section>
    </div>
  );
}
