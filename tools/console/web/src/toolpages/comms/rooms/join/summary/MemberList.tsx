// Who is in the room, in the daemon's order, and whether you know each key (spec 6.2 item 3).
import { useState } from "react";
import type { ReactNode } from "react";
import type { Person } from "../../../../../api/rooms";
import { look, PersonKey, PersonLabel, PersonName } from "../../../../../rooms";
import { Button, Mark } from "../../../../../ui";

export function MemberList({ members }: { members: readonly Person[] }): ReactNode {
  const [isFull, setIsFull] = useState(false);
  if (members.length === 0) {
    return (
      <p className={look.line} role="status">
        <Mark shape="cross" /> Couldn&apos;t check who is in the room.
      </p>
    );
  }
  return (
    <div>
      <ul className={look.rows} aria-label="Members">
        {members.map((person) => (
          <li key={person.key}>
            <span className={look.tag}>{person.role ?? "role: couldn't check"}</span>
            <span className={look.name}>
              <PersonKey person={person} /> <PersonName person={person} />
            </span>
            <span className={look.meta}>
              <PersonLabel person={person} />
              {isFull && <code>{person.keyFull}</code>}
            </span>
          </li>
        ))}
      </ul>
      <Button expanded={isFull} onClick={() => setIsFull(!isFull)}>
        Show full keys
      </Button>
    </div>
  );
}
