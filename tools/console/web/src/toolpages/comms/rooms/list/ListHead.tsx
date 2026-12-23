// The list's two buttons: make a room, or join one.
import { look } from "../../../../rooms";
import { Button } from "../../../../ui";
import { openPlace } from "../nav";
import type { Place } from "../nav";

export function ListHead({ open }: { open: Place["kind"] | null }) {
  return (
    <div className={look.buttons} data-list-head>
      <Button expanded={open === "create"} onClick={() => openPlace({ kind: "create" })}>
        New room
      </Button>
      <Button expanded={open === "join"} onClick={() => openPlace({ kind: "join" })}>
        Join with a code
      </Button>
    </div>
  );
}
