// The mail page's Advanced block (ds4 comms spec 1): where the sign-ins, the client file and
// the downloads are, the scopes in words, whether sending asks first, and how to add an
// account. No token, no `.bin` path and no address book is shown. All text.
import { useMemo } from "react";
import type { AdvancedData } from "../../frame";
import { FactList, styles } from "../shared";
import { parseMailAdvanced } from "./parse";

/** Fixed words: what the app may do with a Gmail account. */
const SCOPES = "gmail.readonly, gmail.compose (no delete, no labels)";

/** The block. */
export function MailAdvanced({ data }: { data: AdvancedData }) {
  const extra = useMemo(() => parseMailAdvanced(data.extra), [data.extra]);
  if (!extra) return <p className={styles.quiet}>Reading…</p>;
  return (
    <div className={styles.view}>
      <FactList
        facts={[
          { term: "Accounts", value: `${extra.accountsSaved} saved · `, copy: extra.accountsDir },
          extra.clientFile.isPresent
            ? { term: "Client file", value: "present · ", copy: extra.clientFile.path }
            : { term: "Client file", value: "missing: see SETUP.md" },
          { term: "Scopes", value: SCOPES },
          {
            term: "Downloads",
            value: `${extra.downloads.files} files · `,
            copy: extra.downloads.path,
          },
          {
            term: "Send confirm",
            value: extra.isSendConfirmed
              ? "On · every mail_send_draft asks on this PC"
              : "Off · sends don't ask",
          },
        ]}
      />
      <p className={styles.quiet}>
        To add an account: run setup again, or{" "}
        <code>mail add &lt;alias&gt; --email &lt;address&gt;</code> in a terminal.
      </p>
    </div>
  );
}
