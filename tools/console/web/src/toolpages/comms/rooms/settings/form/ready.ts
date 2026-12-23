// What the console holds as `not_built` (rooms/actions/held.py). A screen checks here and
// says `Not available yet` instead of offering a button that can't work. Flip one, in its own
// reviewed change, when its route stops being held. The mock's own build turns them on, so the
// screens can be looked at; a served build never does.
const isMockBuild = import.meta.env.MODE === "rooms-mock";

export const READY = {
  /** `{room}/opt-in`: on, now that permissions count only for their own opt-in. */
  optIn: true,
  /** `{room}/file-open` and `file-show`. */
  fileOpen: true,
  /** `relay-limits`. */
  relayLimits: isMockBuild,
} as const;
