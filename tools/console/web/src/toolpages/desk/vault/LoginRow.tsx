// One login on the Vault page (ds5 4): the last fill's tag, the name and id, the fill's time,
// then the refusal reason, the registered hosts and the policy, and Edit / Change password /
// Remove. Edit swaps the body for the form. Every string is text. There is no username or
// password here: those are typed only in the vault's own window on this PC.
import { useState } from "react";
import styles from "../desk.module.css";
import { StateTag, whenWords } from "../shared";
import { BUSY_REASON, LoginActions } from "./actions/LoginActions";
import type { VaultHooks } from "./actions/LoginActions";
import { OutcomeLine } from "./actions/OutcomeLine";
import type { VaultOutcome } from "./actions/vaultActions";
import { LoginForm } from "./form/LoginForm";
import type { Login } from "./parse";
import { loginLook, policyWords } from "./vaultWords";

/** The row. */
export function LoginRow({
  login,
  takenIds,
  hooks,
  outcome,
}: {
  login: Login;
  takenIds: readonly string[];
  hooks: VaultHooks;
  /** The last action's result when it was about this login. */
  outcome: VaultOutcome | null;
}) {
  const [isEditing, setIsEditing] = useState(false);
  const look = loginLook(login.lastFill);
  const fill = login.lastFill;
  if (isEditing) {
    return (
      <li className={styles.row}>
        <LoginForm
          mode="edit"
          login={login}
          takenIds={takenIds}
          disabledReason={hooks.busy && hooks.busy !== "edit" ? BUSY_REASON : undefined}
          onPending={hooks.onPending}
          onDone={(outcome) => {
            if (outcome.ok) setIsEditing(false);
            hooks.onDone(outcome, login.id);
          }}
          onCancel={() => setIsEditing(false)}
        />
        <OutcomeLine outcome={outcome} />
      </li>
    );
  }
  return (
    <li className={styles.row}>
      <div className={styles.line1}>
        <StateTag shape={look.shape} word={look.word} />
        <span className={styles.name}>
          <strong>{login.name}</strong> <code>{login.id}</code>
        </span>
        <span className={styles.figure}>{fill ? whenWords(fill.at) : ""}</span>
        <div className={styles.rowBody}>
          <p className={styles.line2}>
            {look.reason && <strong>{look.reason}</strong>}
            {login.origins.length > 0 && (
              <span>
                origins{" "}
                {login.origins.map((host) => (
                  <span key={host}>
                    <code>{host}</code>{" "}
                  </span>
                ))}
              </span>
            )}
            <span>{policyWords(login.isNeverConfirm)}</span>
            {fill?.isAuto && fill.host && <span>last on {fill.host} · auto-approved</span>}
          </p>
          <LoginActions {...hooks} login={login} onEdit={() => setIsEditing(true)} />
        </div>
      </div>
      <OutcomeLine outcome={outcome} />
    </li>
  );
}
