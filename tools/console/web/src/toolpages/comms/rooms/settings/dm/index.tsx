// A direct message's settings (spec 16, contract Amendments 53 and 63): who it is with, the
// shared folder, ending and blocking, and the conversations before this one.
import type { DmRow } from "../../../../../api/rooms";
import { keyedName, look, refreshRoom } from "../../../../../rooms";
import { Button } from "../../../../../ui";
import { openRoom } from "../../nav";
import type { SectionProps } from "../parts";
import { EndDm } from "./EndDm";
import { Folder } from "./Folder";

/** An earlier conversation offers nothing but the way to the current one: ending or blocking
 *  from here would leave the current one and its folder running (Amendment 63). */
function Earlier({ current }: { current: string }) {
  return (
    <>
      <p className={look.hint}>This is an earlier conversation.</p>
      <div>
        <Button onClick={() => openRoom(current)}>Open the current one</Button>
      </div>
    </>
  );
}

function OlderList({ older }: { older: readonly string[] }) {
  if (older.length === 0) return null;
  return (
    <div className={look.field}>
      <p>Earlier conversations</p>
      <div className={look.buttons}>
        {older.map((id, index) => (
          <Button key={id} onClick={() => openRoom(id)}>
            Earlier conversation {index + 1}
          </Button>
        ))}
      </div>
    </div>
  );
}

function Current({ dm, refresh }: { dm: DmRow; refresh(): void }) {
  return (
    <>
      {dm.state === "open" && <Folder dm={dm} refresh={refresh} />}
      <EndDm dm={dm} refresh={refresh} />
      <OlderList older={dm.older} />
    </>
  );
}

export function DmSection({ room, refreshList }: SectionProps) {
  const { dm } = room;
  if (!dm) return <p className={look.hint}>Couldn&apos;t check this direct message</p>;
  const refresh = () => {
    refreshRoom(dm.id);
    refreshList();
  };
  return (
    <div className={look.form}>
      <p>With {keyedName(dm.person)}</p>
      {/* Keyed: a question asked about one person never stays up for another. */}
      {dm.current ? (
        <Earlier current={dm.current} />
      ) : (
        <Current key={dm.id} dm={dm} refresh={refresh} />
      )}
    </div>
  );
}
