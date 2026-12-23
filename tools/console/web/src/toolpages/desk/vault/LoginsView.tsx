// The Vault view (ds5 4): a summary line with Add login, one row per login with its last fill and
// Edit / Change password / Remove, and the last action's outcome in words. Names, ids, hosts,
// policy words and counts only: a username or password is typed in the vault's own window on
// this PC, never here. One vault window at a time: while one is open every other button is off.
import { useMemo, useState } from "react";
import { Button } from "../../../ui";
import type { ListState } from "../../frame";
import styles from "../desk.module.css";
import { BUSY_REASON } from "./actions/LoginActions";
import type { VaultHooks } from "./actions/LoginActions";
import { OutcomeLine } from "./actions/OutcomeLine";
import type { VaultOutcome } from "./actions/vaultActions";
import { PENDING_WORDS } from "./actions/vaultActions";
import type { VaultActionKind } from "./actions/vaultActions";
import { LoginForm } from "./form/LoginForm";
import { LoginRow } from "./LoginRow";
import { parseVaultView } from "./parse";
import { summaryWords } from "./vaultWords";

const NOTE =
  "Add login, Edit, Change password and Remove open the vault's own window on this PC: usernames and passwords never pass through this page. Fills happen in the browser and ask you in the desktop dialog unless a login fills without asking.";

/** The last outcome and which login it is about ("" for an add). */
interface Last {
  outcome: VaultOutcome;
  id: string;
}

/** The Vault sheet's content. */
export function LoginsView({ data, state }: { data: unknown; state: ListState }) {
  const view = useMemo(() => parseVaultView(data), [data]);
  const [isAdding, setIsAdding] = useState(false);
  const [busy, setBusy] = useState<VaultActionKind | null>(null);
  const [last, setLast] = useState<Last | null>(null);
  if (!view) return state.empty;
  const takenIds = view.logins.map((login) => login.id);
  const hooks: VaultHooks = {
    busy,
    onPending: (kind) => {
      setBusy(kind);
      if (kind) setLast(null);
    },
    onDone: (outcome, id) => {
      setLast({ outcome, id });
      state.refresh();
    },
  };
  // An outcome shows under its row while the row exists, else (add, a removed login) above the list.
  const isRowOutcome = last !== null && takenIds.includes(last.id);
  return (
    <div className={styles.view}>
      <div className={styles.summary}>
        {view.logins.length > 0 && <p>{summaryWords(view)}</p>}
        {!isAdding && (
          <Button
            primary
            disabledReason={busy ? BUSY_REASON : undefined}
            onClick={() => setIsAdding(true)}
          >
            Add login
          </Button>
        )}
      </div>
      {isAdding && (
        <LoginForm
          mode="add"
          takenIds={takenIds}
          disabledReason={busy && busy !== "add" ? BUSY_REASON : undefined}
          onPending={hooks.onPending}
          onDone={(outcome) => {
            if (outcome.ok) setIsAdding(false);
            hooks.onDone(outcome, "");
          }}
          onCancel={() => setIsAdding(false)}
        />
      )}
      {(busy === "password" || busy === "remove") && (
        <OutcomeLine outcome={null} pending={PENDING_WORDS[busy]} />
      )}
      {last && !isRowOutcome && <OutcomeLine outcome={last.outcome} />}
      {view.logins.length === 0 ? (
        state.empty
      ) : (
        <ul className={styles.rows}>
          {view.logins.map((login) => (
            <LoginRow
              key={login.id}
              login={login}
              takenIds={takenIds}
              hooks={hooks}
              outcome={last?.id === login.id ? last.outcome : null}
            />
          ))}
        </ul>
      )}
      <p className={styles.quiet}>{NOTE}</p>
    </div>
  );
}
