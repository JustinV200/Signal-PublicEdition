// "Paired with this console": the phones the console's own phone door knows, from its own file.
// Tailscale's phone list and this one can't be matched to each other, and the page says so rather
// than imply they are the same phone. Labels are text.
import { pairedWords } from "./fleetWords";
import type { PhoneAccess } from "./parse";
import styles from "./fleet.module.css";

const CONSOLE = "uv run --project tools/console --frozen --no-sync console";
const PAIR_COMMAND = `${CONSOLE} phone pair`;
const ENABLE_COMMAND = `${CONSOLE} phone enable --host pc.<tailnet>.ts.net --login <your Tailscale login>`;

function Words({ access, now }: { access: PhoneAccess; now: number }) {
  if (access.kind === "error") return <p className={styles.warn}>! {access.words}</p>;
  if (access.kind === "off") {
    return (
      <p className={styles.quiet}>
        Phone access is off, so no phone can connect and none can be paired. Phones paired earlier
        stay paired unless unused for 30 days, and connect again once it is on. To turn it on, run{" "}
        <code>{ENABLE_COMMAND}</code> in the Signal folder.
      </p>
    );
  }
  if (access.phones.length === 0) {
    return (
      <p className={styles.quiet}>
        No phone is paired. In the Signal folder, run <code>{PAIR_COMMAND}</code>, then open the
        link it prints on the phone within 10 minutes.
      </p>
    );
  }
  return (
    <>
      <ul className={styles.rows}>
        {access.phones.map((phone, index) => (
          <li key={`${index}:${phone.label}`} className={styles.pairedRow}>
            <span className={styles.name} title={phone.label}>
              {phone.label}
            </span>
            <span className={styles.pairedWhen}>{pairedWords(phone, now)}</span>
          </li>
        ))}
      </ul>
      <p className={styles.quiet}>
        Tailscale and the console list phones separately, so these are not matched to Tailscale's
        phones.
      </p>
    </>
  );
}

/** The block, under Phones. */
export function PairedPhones({ access, now }: { access: PhoneAccess; now: number }) {
  return (
    <div className={styles.paired}>
      <h4 className={styles.quiet}>Paired with this console</h4>
      <Words access={access} now={now} />
    </div>
  );
}
