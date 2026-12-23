// The rooms mock's threads: one message as the console sends it, and what a room and a DM start
// with. The `--rooms thread-*` states build theirs in states/. Dev only.
import { at, hex, named, PEOPLE } from "./people.mjs";

export const message = (hash, who, kind, text, extra = {}) => ({
  hash,
  author: who.key,
  authorName: who.name,
  keyShort: who.keyShort,
  keyFull: who.keyFull,
  mine: who === PEOPLE.you,
  at: at("19:05:00"),
  placedAt: null,
  kind,
  text,
  mentionsMe: false,
  ask: null,
  asker: null,
  runner: null,
  questions: null,
  question: null,
  answers: null,
  ...extra,
});

export const chat = () => [
  message(hex("c001"), PEOPLE.sam, "chat", "Pushed the session fix."),
  message(hex("c002"), PEOPLE.you, "chat", "Nice, pulling it now."),
  message(hex("c003"), PEOPLE.sam, "chat", "@Ali Khan can you check the test?", {
    mentionsMe: true,
  }),
];

/** A DM's messages: from the two people in it and nobody else. */
export const dmChat = (them) => [
  message(hex("d001"), them, "chat", "Got a minute?"),
  message(hex("d002"), PEOPLE.you, "chat", "Sure, what's up?"),
];

export const agentThread = () => {
  const sam = named(PEOPLE.sam);
  return [
    message(hex("00a1"), PEOPLE.sam, "ask", "Which test fails?", { runner: sam }),
    message(hex("00a2"), PEOPLE.sam, "reply", "`test_session` fails.", {
      at: at("19:06:10"),
      ask: hex("00a1"),
      asker: sam,
    }),
    message(hex("00a3"), PEOPLE.you, "ask", "Fix the flaky test.", {
      at: at("19:08:00"),
      runner: named(PEOPLE.you),
    }),
  ];
};

/** Your own ask, waiting on a question to you; its message is in `agentThread`. */
export const asks = () => [
  {
    ask: hex("00a3"),
    asker: named(PEOPLE.you),
    runner: named(PEOPLE.you),
    mine: true,
    since: at("19:08:00"),
    state: "asking",
    run: "run-1",
  },
];
