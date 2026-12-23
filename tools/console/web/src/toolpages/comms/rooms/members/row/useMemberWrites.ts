// A row's one-click writes: message, promote, demote and kick, each about this row's key.
import { useState } from "react";
import { demoteMember, kickMember, openDm, promoteMember } from "../../../../../api/rooms";
import { refreshRoom, useRoomAction } from "../../../../../rooms";
import { openRoom, useStillHere } from "../../nav";

const ROLE_WRITES = {
  promote: { call: promoteMember, lead: "Not promoted", what: "Promote" },
  demote: { call: demoteMember, lead: "Not demoted", what: "Demote" },
  kick: { call: kickMember, lead: "Not kicked", what: "Kick" },
};

/** `report` gets what else a done change did, under the change's name ("Kick"). */
export function useMemberWrites(
  room: string,
  member: string,
  refreshList: () => void,
  report: (what: string, also: string[] | null) => void,
) {
  const action = useRoomAction();
  const mark = useStillHere();
  // Promote, demote and kick open the desktop dialog; a message doesn't.
  const [usesDialog, setUsesDialog] = useState(false);
  const change = async (verb: keyof typeof ROLE_WRITES) => {
    setUsesDialog(true);
    const { call, lead, what } = ROLE_WRITES[verb];
    const done = await action.run((): ReturnType<typeof call> => call(room, member), { lead });
    if (done) report(what, done.also);
    refreshRoom(room);
    refreshList();
  };
  const message = async () => {
    setUsesDialog(false);
    const stillHere = mark();
    const done = await action.run(() => openDm(member), {
      lead: "Couldn't open the direct message",
    });
    if (!done?.room) return;
    refreshList();
    if (stillHere()) openRoom(done.room);
  };
  return { action, usesDialog, change, message };
}
