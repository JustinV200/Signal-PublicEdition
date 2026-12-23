// The mail accounts the `Account` select offers (`GET /api/scheduler/mail-accounts`), read once,
// the first time the mail kind is shown (the same read-once pattern as `useSkills`).
import { useEffect, useState } from "react";
import { getMailAccounts } from "../../../../../api/scheduler";
import type { MailAccount } from "../../../../../api/scheduler";

export interface MailAccountsRead {
  status: "idle" | "reading" | "ready" | "failed";
  accounts: MailAccount[];
  error: string;
}

/** Reads the accounts once `isWanted` is true. */
export function useMailAccounts(isWanted: boolean): MailAccountsRead {
  const [read, setRead] = useState<{ accounts: MailAccount[]; error: string; isDone: boolean }>({
    accounts: [],
    error: "",
    isDone: false,
  });

  useEffect(() => {
    if (!isWanted || read.isDone) return;
    let isCurrent = true;
    getMailAccounts().then(
      (accounts) => isCurrent && setRead({ accounts, error: "", isDone: true }),
      (error: unknown) =>
        isCurrent &&
        setRead({
          accounts: [],
          error: error instanceof Error ? error.message : String(error),
          isDone: true,
        }),
    );
    return () => {
      isCurrent = false;
    };
  }, [isWanted, read.isDone]);

  if (!read.isDone) return { status: isWanted ? "reading" : "idle", accounts: [], error: "" };
  return { status: read.error ? "failed" : "ready", accounts: read.accounts, error: read.error };
}
