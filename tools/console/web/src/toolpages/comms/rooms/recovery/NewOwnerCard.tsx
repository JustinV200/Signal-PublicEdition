// The "needs you" card for an owner who hasn't saved the recovery code: a new owner, whoever
// just made the room, or after a Done that didn't get through. It only opens the
// recovery pane and makes no request.
import { look, plainName } from "../../../../rooms";
import { Button, Mark } from "../../../../ui";
import { openPlace } from "../nav";
import type { StackCardProps } from "../room/types";

export function NewOwnerCard({ room }: StackCardProps) {
  const name = plainName(room.name);
  return (
    <div className={look.card} role="group" aria-label="Recovery code">
      <p className={look.lead}>
        <Mark shape="diamond" /> Save the recovery code for {name}
      </p>
      <p>Owner-only actions stay off until you save the recovery code.</p>
      <div className={look.buttons}>
        <Button
          primary
          onClick={() => openPlace({ kind: "recovery", room: room.id, name: room.name })}
        >
          Save your recovery code
        </Button>
      </div>
    </div>
  );
}
