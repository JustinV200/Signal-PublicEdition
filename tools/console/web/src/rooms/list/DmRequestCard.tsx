// Someone asking to message you, with the buttons the caller gives it (spec 16).
import type { ReactNode } from "react";
import type { DmRequest } from "../../api/rooms";
import look from "../look/look.module.css";
import { KeyedName } from "../people/KeyedName";
import { PersonLabel } from "../people/PersonLabel";
import { RoomName } from "../people/RoomName";
import styles from "./list.module.css";

/** Who wants to message you, from which shared room, and the caller's buttons. */
export function DmRequestCard({ request, actions }: { request: DmRequest; actions: ReactNode }) {
  return (
    <div className={styles.row}>
      <span className={styles.lead}>
        <KeyedName person={request.person} /> wants to message you
      </span>
      <span className={styles.sub}>
        in <RoomName name={request.room.name} />
      </span>
      <span className={styles.sub}>
        <PersonLabel person={request.person} />
      </span>
      <span className={`${styles.sub} ${look.buttons}`}>{actions}</span>
    </div>
  );
}
