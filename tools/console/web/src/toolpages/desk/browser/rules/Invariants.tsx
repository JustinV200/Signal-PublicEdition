// What this page can't change, in words: the Duo rule, where logins come from and the password
// field setting of the profile (read-only: it is set in the file by hand, never here).
import { Mark } from "../../../../ui";
import styles from "./rules.module.css";

const DUO_WORDS = "Duo prompts are yours alone: Claude can't click or type on a Duo screen.";
const LOGIN_WORDS =
  "Logins are filled only from the vault, which asks as each login's policy says.";
const SECRET_OFF_WORDS = "Claude can't type into password or code fields.";
const SECRET_ON_WORDS =
  "This profile lets Claude type passwords and codes for the job runner's throwaway accounts only. That's set in the file by hand, never here.";

/** The "Always on, not changeable here" block. */
export function Invariants({ allowSecretFields }: { allowSecretFields: boolean }) {
  const words = [DUO_WORDS, LOGIN_WORDS, allowSecretFields ? SECRET_ON_WORDS : SECRET_OFF_WORDS];
  return (
    <div className={styles.group}>
      <h4 className={styles.groupHead}>Always on, not changeable here</h4>
      <ul className={styles.plainList}>
        {words.map((line) => (
          <li key={line}>
            <Mark shape="square" /> {line}
          </li>
        ))}
      </ul>
    </div>
  );
}
