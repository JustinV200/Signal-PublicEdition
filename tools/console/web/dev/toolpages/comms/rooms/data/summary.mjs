// The pre-join and opt-in summary, worked out from the room or the invite it is about, so the
// screen that explains the risk agrees with the card that opened it. Dev only.
import { hex, PEOPLE, person } from "./parts.mjs";

const NONE = {
  sharedFolder: false,
  roomSkills: false,
  roomAgent: false,
  requestsToYourMain: false,
  codeWipSharing: false,
  intents: false,
};
const ALL = Object.fromEntries(Object.keys(NONE).map((name) => [name, true]));

const MODES = {
  full_trust: { allows: ALL, line: "Full trust: members' agents can run tools." },
  secure: {
    allows: { ...ALL, roomSkills: false, requestsToYourMain: false },
    line: "Secure: files and code are shared; no skills or requests to your main.",
  },
  read_only_agent: {
    allows: { ...NONE, sharedFolder: true, roomAgent: true },
    line: "Read-only agent: the room agent only reads.",
  },
  chat_only: { allows: NONE, line: "Chat only: messages, no agent and no files." },
};

/** Who a join by code finds: with someone new, and someone whose key changed. */
export const codeMembers = () => [
  PEOPLE.dana,
  PEOPLE.sam,
  PEOPLE.priya,
  person("e7e7", "Jo Park", "member", "different_key", "a different key than the Jo you know"),
];

/** The hash `join-confirm` must send back. */
export const SUMMARY_HASH = hex("5a5a");

export function summary({ room, name, mode = "full_trust", members, hash = SUMMARY_HASH }) {
  return {
    ready: true,
    summary: {
      room,
      name,
      members: members ?? codeMembers(),
      mode,
      modeLine: MODES[mode].line,
      allows: MODES[mode].allows,
      model: null,
      payer: { runsOn: "asker", member: null, text: "Each member's asks run on their own PC." },
      joinReport: { automatic: ["Signal tools you have set up"], optIn: ["files", "scripts"] },
      ipNotice: "Members can see your IP address.",
      fullTrustWarning: mode === "full_trust" ? ["Members' asks can use tools on this PC."] : null,
      hash,
    },
  };
}
