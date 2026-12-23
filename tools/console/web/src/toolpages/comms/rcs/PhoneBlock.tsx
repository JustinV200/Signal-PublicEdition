// The Texts page's Phone block (ds4 comms spec 4): the phone's state as a word and a mark,
// the facts behind it, each warning rcs raised as a `!` line and the update counts. The
// view's own reading of `rcs status`, so it holds with or without the setup check.
import { StateTag, styles as common, whenShort } from "../shared";
import { phoneLook, updatesWords } from "./textsWords";
import type { TextsData } from "./parse";
import styles from "./rcs.module.css";

/** Said after the daemon words when the phone has gone quiet. */
const UNREACHABLE_NOTE = "; it texts you if this lasts over 30 min";

/** The facts after the state word: `phone responding · last sync 14:02 · daemon running`. */
function facts(
  view: TextsData,
  now: number,
  wordIsFine: boolean,
  isUnreachable: boolean,
): string[] {
  const { phone } = view;
  if (phone.paired === null) return [phone.message];
  if (phone.paired === false) return [];
  const daemon = phone.isDaemonRunning ? "daemon running" : "the daemon isn't running";
  return [
    wordIsFine ? `phone ${phone.phone || "unknown"}` : "paired",
    ...(phone.lastSync ? [`last sync ${whenShort(phone.lastSync, now)}`] : []),
    daemon + (isUnreachable ? UNREACHABLE_NOTE : ""),
  ];
}

/** The block. */
export function PhoneBlock({ view, now }: { view: TextsData; now: number }) {
  const look = phoneLook(view.phone);
  const wordIsFine = look.word === "paired and syncing";
  const lines = facts(view, now, wordIsFine, look.word === "phone unreachable");
  return (
    <div className={styles.phone}>
      <p className={styles.lead}>
        <b>Phone</b> <StateTag shape={look.shape} word={look.word} />
        {lines.length > 0 && <span className={common.quiet}>· {lines.join(" · ")}</span>}
      </p>
      {view.phone.warnings.map((warning) => (
        <p key={warning} className={common.warnline}>
          ! {warning}
        </p>
      ))}
      <p className={common.quiet}>
        Updates to you: {updatesWords(view.notify)} · texting other people is{" "}
        {view.isTextingOthers ? "on" : "off"}
      </p>
    </div>
  );
}
