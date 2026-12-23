// Owner changes. They wait for the daemon's new shapes (contract Amendments 52 and 55), so
// every button here is off and this calls nothing.
// TODO: m4-rooms' ownership redesign fills these in.
import { useEffect, useRef } from "react";
import type { ComponentType } from "react";
import { look, NOT_BUILT_WORDS } from "../../../../../rooms";
import { Button } from "../../../../../ui";
import { takeFocus, useNav } from "../../nav";
import type { SectionProps } from "../parts";
import { isOutOfRoom } from "../sections";

const CHANGES = ["Hand over ownership…", "Step down…", "Replace a stolen key…", "Leave as owner…"];

export const Ownership: ComponentType<SectionProps> = ({ room }) => {
  const ref = useRef<HTMLParagraphElement>(null);
  const { focus } = useNav();
  // `handover:<key>` from a member's row.
  useEffect(() => {
    const target = focus?.target;
    if (!target?.startsWith("handover:") || !ref.current) return;
    if (takeFocus(room.id, target)) ref.current.focus();
  }, [focus, room.id]);

  if (room.you.role !== "owner" || isOutOfRoom(room.standing)) return null;
  return (
    <div className={look.field}>
      <p ref={ref} tabIndex={-1} className={look.hint}>
        Owner changes: {NOT_BUILT_WORDS}
      </p>
      <div className={look.buttons}>
        {CHANGES.map((label) => (
          <Button key={label} offReason={NOT_BUILT_WORDS} onClick={() => {}}>
            {label}
          </Button>
        ))}
      </div>
      <p className={look.hint}>Without your recovery code you can still end the room.</p>
    </div>
  );
};
