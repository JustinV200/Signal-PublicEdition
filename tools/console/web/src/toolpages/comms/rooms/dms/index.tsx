// New direct message (spec 16, contract Amendment 53): pick someone you share a room with.
import { useState } from "react";
import { blockPerson, openDm } from "../../../../api/rooms";
import {
  ActionLine,
  keyedName,
  look,
  PersonLabel,
  plainName,
  useRoomAction,
} from "../../../../rooms";
import { EmptyState } from "../../../../empty";
import { Button, Mark } from "../../../../ui";
import { openRoom, useStillHere } from "../nav";
import type { PlaceProps } from "../nav";
import { matches } from "./people";
import type { Reachable } from "./people";
import { usePeople } from "./usePeople";

const WAITING_WORDS =
  "Nobody can write until the other person accepts. If they asked you first, opening it accepts.";

interface PeopleRowsProps {
  people: readonly Reachable[];
  isPending: boolean;
  onPick(key: string): void;
}

function PeopleRows({ people, isPending, onPick }: PeopleRowsProps) {
  return (
    <ul className={look.rows}>
      {people.map(({ member, rooms }) => (
        <li key={member.key}>
          {member.online === null ? (
            <span>? couldn&apos;t check</span>
          ) : (
            <span>
              <Mark shape={member.online ? "disc" : "ring"} />{" "}
              {member.online ? "online" : "offline"}
            </span>
          )}
          <span className={look.name} title={member.keyFull}>
            {keyedName(member)}
          </span>
          <div className={look.meta}>
            <span>in {rooms.map((room) => plainName(room)).join(", ")}</span>
            <PersonLabel person={member} />
          </div>
          <div className={look.acts}>
            <Button
              pending={isPending}
              ariaLabel={`Message ${keyedName(member)}`}
              onClick={() => onPick(member.key)}
            >
              Message
            </Button>
          </div>
        </li>
      ))}
    </ul>
  );
}

export { yourRooms } from "./people";

export default function NewDmPane({ listing, refreshList }: PlaceProps<"newDm">) {
  const { people, missed } = usePeople(listing);
  const [query, setQuery] = useState("");
  const action = useRoomAction();
  const mark = useStillHere();
  const unblocking = useRoomAction();
  // Who was pressed last: an unblock belongs to them alone.
  const [picked, setPicked] = useState<string | null>(null);
  const blocked =
    action.outcome?.code === "you_blocked"
      ? people?.find(({ member }) => member.key === picked)?.member
      : undefined;
  const unblock = async (key: string) => {
    const options = { lead: "Couldn't unblock", done: "Unblocked." };
    const done = await unblocking.run(() => blockPerson(key, false), options);
    if (done) action.clear();
  };
  const open = async (key: string) => {
    setPicked(key);
    const stillHere = mark();
    const done = await action.run(() => openDm(key), { lead: "Couldn't open the direct message" });
    if (!done?.room) return;
    refreshList();
    if (stillHere()) openRoom(done.room);
  };
  const found = people?.filter(({ member }) => matches(member, query)) ?? [];
  return (
    <div className={look.form}>
      <h2>New direct message</h2>
      <p className={look.hint}>{WAITING_WORDS}</p>
      <label className={look.field}>
        Name or key
        <input
          type="search"
          autoFocus
          value={query}
          onChange={(event) => setQuery(event.target.value)}
        />
      </label>
      <ActionLine action={action} />
      {blocked && (
        <div className={look.buttons}>
          <Button pending={unblocking.isPending} onClick={() => void unblock(blocked.key)}>
            Unblock {keyedName(blocked)}
          </Button>
        </div>
      )}
      <ActionLine action={unblocking} />
      {people === null && <p role="status">Reading people…</p>}
      {missed > 0 && (
        <p className={look.line} role="status">
          ? Couldn&apos;t check every room, so people may be missing.
        </p>
      )}
      {people?.length === 0 && missed === 0 && (
        <EmptyState label="No direct messages">Message anyone you share a room with.</EmptyState>
      )}
      {!!people?.length && found.length === 0 && <p role="status">Nobody matches that.</p>}
      <PeopleRows people={found} isPending={action.isPending} onPick={(key) => void open(key)} />
    </div>
  );
}
