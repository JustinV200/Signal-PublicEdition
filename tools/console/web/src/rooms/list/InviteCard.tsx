// An invite by name, with the buttons the caller gives it (spec 4 item 1).
import type { ReactNode } from "react";
import type { InviteRow } from "../../api/rooms";
import look from "../look/look.module.css";
import { KeyedName } from "../people/KeyedName";
import { PersonLabel } from "../people/PersonLabel";
import { RoomName } from "../people/RoomName";
import { MODE_NAMES } from "../words/roomWords";
import { expiresWords } from "../words/timeWords";
import styles from "./list.module.css";

/** Who invited you to what, until when, and the caller's buttons. */
export function InviteCard(props: { invite: InviteRow; now: number; actions: ReactNode }) {
  const { invite, now, actions } = props;
  const facts = [expiresWords(invite.expiresAt, now), invite.mode && MODE_NAMES[invite.mode]];
  return (
    <div className={styles.row}>
      <span className={styles.lead}>
        <KeyedName person={invite.inviter} /> invited you to <RoomName name={invite.roomName} />
      </span>
      <span className={styles.sub}>
        <PersonLabel person={invite.inviter} />
      </span>
      <span className={styles.sub}>{facts.filter(Boolean).join(" · ")}</span>
      <span className={`${styles.sub} ${look.buttons}`}>{actions}</span>
    </div>
  );
}
