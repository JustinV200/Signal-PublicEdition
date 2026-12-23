// A login row's three actions: Edit, Change password and Remove. Edit opens the form (the row
// owns it); Change password runs straight away (the vault's window is the confirm); Remove asks
// in place first, then the vault asks again in its own dialog. While any vault window is open
// every button here is off with that reason. The page never sees a secret.
import { useState } from "react";
import { Button, ConfirmInPlace } from "../../../../ui";
import styles from "../../desk.module.css";
import type { Login } from "../parse";
import { runVaultAction } from "./vaultActions";
import type { VaultActionKind, VaultOutcome } from "./vaultActions";

/** What a row and the view share about the one vault window. */
export interface VaultHooks {
  /** The action whose window is open now, if any. */
  busy: VaultActionKind | null;
  onPending: (kind: VaultActionKind | null) => void;
  /** `id` is the login the outcome is about. */
  onDone: (outcome: VaultOutcome, id: string) => void;
}

export const BUSY_REASON = "A vault window is open on this PC.";

interface LoginActionsProps extends VaultHooks {
  login: Login;
  onEdit: () => void;
}

/** The three buttons (or the Remove question in their place). */
export function LoginActions({ login, busy, onPending, onDone, onEdit }: LoginActionsProps) {
  const [isRemoving, setIsRemoving] = useState(false);
  const reason = busy ? BUSY_REASON : undefined;
  const run = async (kind: VaultActionKind, body: object) => {
    onPending(kind);
    const outcome = await runVaultAction(kind, body);
    onPending(null);
    onDone(outcome, login.id);
  };
  if (isRemoving) {
    return (
      <ConfirmInPlace
        question={`Remove ${login.name}? The vault asks you to Allow it on this PC next.`}
        onYes={async () => {
          await run("remove", { id: login.id });
          setIsRemoving(false);
        }}
        onNo={() => setIsRemoving(false)}
      />
    );
  }
  return (
    <span className={styles.acts}>
      <Button quietReason={reason} onClick={onEdit}>
        Edit
      </Button>
      <Button quietReason={reason} onClick={() => void run("password", { id: login.id })}>
        Change password
      </Button>
      <Button quietReason={reason} onClick={() => setIsRemoving(true)}>
        Remove
      </Button>
    </span>
  );
}
