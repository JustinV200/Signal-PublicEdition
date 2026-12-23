// One mail account (ds4 comms spec 1): its status as a word and a mark, the alias and
// address, the count of new and sent mail, and under an ok account its newest three messages
// of the filter's direction (the rest behind Show all). A sign-in that needs doing again says how, in words and a
// command to copy; nothing here starts a sign-in. Senders, recipients and subjects are email
// text and render as text only.
import { useState } from "react";
import { Button } from "../../../ui";
import { HealthFix } from "../../../views/setup";
import { StateTag, styles as common, whenShort } from "../shared";
import type { Direction } from "./filter/filterModel";
import { matchesDirection } from "./filter/filterModel";
import { countFor, countWords, hasError } from "./filter/filterWords";
import { accountLook, needsSignIn, signInCommand } from "./mailWords";
import type { MailAccount, MailMessage } from "./parse";
import styles from "./mail.module.css";

/** Messages shown before Show all. */
const SHOWN_MESSAGES = 3;

interface AccountRowProps {
  account: MailAccount;
  /** Epoch ms, for the message times. */
  now: number;
  direction: Direction;
}

/** The name cell: who a message is from, or `to` whom a sent one went. */
function who(message: MailMessage): string {
  return message.direction === "out" ? `to ${message.toName || "no name"}` : message.fromName;
}

/** The row for `account`, with the messages that fit `direction`. */
export function AccountRow({ account, now, direction }: AccountRowProps) {
  const [isOpen, setIsOpen] = useState(false);
  const look = accountLook(account.status);
  const fitting = account.messages.filter((message) => matchesDirection(message, direction));
  const messages = isOpen ? fitting : fitting.slice(0, SHOWN_MESSAGES);
  const isCount =
    account.status === "ok" &&
    !hasError(account, direction) &&
    (countFor(account, direction) ?? 0) > 0;
  return (
    <li className={common.row}>
      <div className={common.line1}>
        <StateTag shape={look.shape} word={look.word} isStrong />
        <span>
          <span className={common.name}>{account.alias}</span>{" "}
          <span className={common.quiet}>{account.email}</span>
        </span>
        <span className={isCount ? common.count : `${common.count} ${common.none}`}>
          {countWords(account, direction)}
        </span>
        {needsSignIn(account) && (
          <HealthFix
            className={common.under}
            fix={`Sign ${account.alias} in again (a browser sign-in, from a terminal).`}
            command={signInCommand(account.alias)}
          />
        )}
        {account.status === "ok" && messages.length > 0 && (
          <ul className={`${common.under} ${styles.msgs}`}>
            {messages.map((message, index) => (
              <li key={index}>
                <time>{whenShort(message.date, now)}</time>
                <span className={styles.dir}>{message.direction === "out" ? "sent" : "in"}</span>
                <span className={styles.from} title={who(message)}>
                  {who(message)}
                </span>
                <span className={styles.subject}>{message.subject}</span>
              </li>
            ))}
          </ul>
        )}
        {fitting.length > SHOWN_MESSAGES && (
          <span className={`${common.under} ${common.meta}`}>
            <Button expanded={isOpen} onClick={() => setIsOpen((open) => !open)}>
              {isOpen ? "Show fewer" : `Show all ${fitting.length}`}
            </Button>
          </span>
        )}
      </div>
    </li>
  );
}
