// `--rooms dm-*`: a direct message with Sam in each state, and a request to you. Dev only.
import { at, hex, PEOPLE } from "../parts.mjs";

const withSam =
  (over) =>
  (state, { makeDm }) => {
    const dm = makeDm(hex("d111"), PEOPLE.sam);
    state.rooms.push({ ...dm, dm: { ...dm.dm, ...over } });
  };

export const DM_STATES = {
  "dm-open": withSam({}),
  "dm-waiting": withSam({ state: "waiting" }),
  "dm-ended": withSam({ state: "ended", older: [hex("d000")] }),
  "dm-blocked": withSam({ state: "ended", blocked: true }),
  // Sam said yes to a folder and you haven't.
  "dm-asked": withSam({ them: true }),
  "dm-folder": withSam({ you: true, them: true }),
  "dm-request": (state) => {
    const { id, name } = state.rooms[0];
    state.dmRequests = [{ person: PEOPLE.priya, room: { id, name }, at: at("14:00:00") }];
  },
};
