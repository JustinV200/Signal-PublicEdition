// Linking a repo: the path, what linking will share, and the button that opens the desktop
// dialog. The typed path is held per room and cleared only by a link that went through.
import { useState } from "react";
import { linkRepo } from "../../../../api/rooms";
import type { RoomHead } from "../../../../api/rooms";
import { ActionLine, createHeldStore, look, refreshRoom, useRoomAction } from "../../../../rooms";
import { Button } from "../../../../ui";
import { inputClass } from "../shared";
import styles from "./code.module.css";

/** The typed path of each room. */
export const paths = createHeldStore<string>();

/** What a link shares at your mode; a lower mode is refused, so it says nothing. */
const HINTS: Partial<Record<RoomHead["yourMode"], string[]>> = {
  full_trust: [
    "Members at Full trust then get your work in it about every 3 minutes, uncommitted changes included.",
    "Agents of members at Secure or Full trust can also ask about it without asking you, and an answer can quote your code.",
  ],
  secure: [
    "Your files aren't sent, but members' agents can ask about this repo without asking you.",
    "This PC's Claude answers from its files, and an answer can quote your code.",
  ],
};

export function LinkRepo({ room, blockedWhy }: { room: RoomHead; blockedWhy: string | null }) {
  const held = paths.use(room.id) ?? "";
  const [isOpen, setIsOpen] = useState(false);
  const link = useRoomAction();
  const path = held.trim();

  const send = async () => {
    const done = await link.run(() => linkRepo(room.id, path), {
      lead: "Not linked",
      done: "Linked.",
    });
    if (done) {
      paths.clear(room.id);
      setIsOpen(false);
    }
    refreshRoom(room.id);
  };
  const cancel = () => {
    paths.clear(room.id);
    setIsOpen(false);
  };

  if (!isOpen && !held) {
    return (
      <>
        <div className={look.buttons}>
          <Button offReason={blockedWhy ?? undefined} onClick={() => setIsOpen(true)}>
            Link a repo…
          </Button>
          {blockedWhy && <span className={look.reason}>{blockedWhy}</span>}
        </div>
        <ActionLine action={link} />
      </>
    );
  }
  const why = blockedWhy ?? (path ? null : "type the folder's path");
  return (
    <div className={look.field}>
      <label className={`${look.field} ${styles.path}`}>
        Full path of the folder on this PC
        <input
          className={inputClass}
          dir="ltr"
          spellCheck={false}
          readOnly={link.isPending}
          value={held}
          onChange={(event) => paths.set(room.id, event.target.value)}
        />
      </label>
      {HINTS[room.yourMode]?.map((line) => (
        <p key={line} className={look.hint}>
          {line}
        </p>
      ))}
      <div className={look.buttons}>
        <Button offReason={why ?? undefined} pending={link.isPending} onClick={send}>
          Link…
        </Button>
        {/* The desktop dialog stays up whatever the page does, so there is no taking it back here. */}
        <Button
          offReason={link.isPending ? "answer the dialog on this PC's desktop" : undefined}
          onClick={cancel}
        >
          Cancel
        </Button>
        {why && <span className={look.reason}>{why}</span>}
      </div>
      <ActionLine action={link} usesDialog />
    </div>
  );
}
