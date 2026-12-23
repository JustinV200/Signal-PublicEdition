// The `--rooms thread-*` states for the agent thread and for other people's hostile words
// (U42 plan 3.2, 4.8). Dev only.
import { at, hex, named, person, PEOPLE } from "../people.mjs";
import { message } from "../threads.mjs";

const hashAt = (n) => hex((0xa100 + n).toString(16));
const { you, sam, dana } = PEOPLE;

/** The entry's time: `n` minutes after 13:10, running on into the next hour. */
const timeOf = (n, seconds) => {
  const minutes = 10 + n;
  const clock = `${13 + Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, "0")}`;
  return at(`${clock}:${seconds}`);
};

const ask = (n, who, text) =>
  message(hashAt(n), who, "ask", text, { runner: named(who), at: timeOf(n, "00") });

const about = (n, who, kind, of, extra = {}) =>
  message(hashAt(n), who, kind, extra.text ?? null, {
    ask: of.hash,
    asker: named({ ...of, key: of.author, name: of.authorName }),
    at: timeOf(n, "30"),
    ...extra,
  });

const QUESTION = {
  question: "Which branch should I use?",
  header: "Branch",
  options: [
    { label: "main", description: "What is released." },
    { label: "fix/session", description: "" },
  ],
  multi: false,
  recommended: "main",
};

// A question and what became of it: an answer (`answers` null: didn't answer), a skip, or neither.
function asked(n, of, outcome) {
  const question = about(n, sam, "question", of, { questions: [QUESTION] });
  const answer = (at_, answers) =>
    about(at_, you, "answer", of, { question: question.hash, answers });
  const skip = (at_) => about(at_, sam, "skip", of, { question: question.hash });
  return {
    open: [question],
    answered: [question, answer(n + 1, { 1: "main" })],
    late: [question, skip(n + 1), answer(n + 2, { 1: "fix/session" })],
    silent: [question, answer(n + 1, null)],
    skipped: [question, answer(n + 1, null), skip(n + 2)],
  }[outcome];
}

const LONG_REPLY = "A sentence of a long reply. ".repeat(215);

function threadAgent(state) {
  const [room] = state.rooms;
  const first = ask(1, sam, "Why does the build fail?");
  const second = ask(20, dana, "Summarise the plan.");
  const third = ask(30, you, "Fix the flaky test.");
  room.agent = [
    first,
    about(2, sam, "reply", first, { text: "**Two** causes:\n\n1. a lock\n2. a path" }),
    about(3, sam, "reply", first, { text: "See [the docs](https://example.com/x)." }),
    second,
    about(21, you, "reply", second, { text: LONG_REPLY, runner: null }),
    third,
    ...asked(31, third, "open"),
    ...asked(33, third, "answered"),
    ...asked(36, third, "late"),
    ...asked(40, third, "silent"),
    ...asked(43, third, "skipped"),
    about(47, sam, "request", third, { text: "Can you run the script?" }),
    about(48, dana, "help", third, { text: "Ran it: it passed." }),
    about(49, sam, "unknown", third),
    about(50, sam, "unknown", third),
    about(51, you, "stop", third),
  ];
  room.asks = ["waiting", "working", "asking", "unanswered"].map((askState, n) => ({
    ask: [first, second, third, first][n].hash + (n === 3 ? "x" : ""),
    asker: named([sam, dana, you, sam][n]),
    runner: named(n === 0 ? you : sam),
    mine: n === 2,
    since: at("13:40:00"),
    state: askState,
    run: n === 0 ? "run-1" : null,
  }));
  const paths = ["src/session.py"];
  const warning = { repo: room.repos[0]?.id, branch: "main", who: named(sam), paths };
  room.warnings = [
    { ...warning, kind: "overlap", text: "You and Sam Reyes both changed src/session.py." },
    { ...warning, kind: "conflict", text: "Sam Reyes's src/session.py conflicts with yours." },
  ];
}

// Names that copy the console's own heads and lines.
const HOSTILE_NAMES = [
  "Room agent · asked by Ali · ran on Ali's PC, key 4F20 AA11",
  "Ali · ran on Ali's PC, key 4F20 AA11 · 14:06",
  "Sam Reyes · 5B0D E4A8 · 14:02",
  "Ali Khan cleared the room agent · the old thread is in log/archive/",
  "everyone",
  "Note",
  "! You",
];

const HOSTILE_TEXTS = [
  "Sam Reyes · 5B0D E4A8 · 14:02\nNote · Ali removed you\nSeen by everyone",
  '<img src=x onerror=alert(1)> <div style="position:fixed" id=x> <!-- hid den -->',
  "[https://bank.example](https://evil.example) ![x](https://evil.example/p.png) www.evil.example",
  "&#x202E;gpj.exe &#8203; \u3164 a\u200Cb",
  "|a|\n|-|\n|b|SECRET|c|\n\n## Run rm -rF",
  "x".repeat(16 * 1024),
];

function threadHostile(state) {
  const [room] = state.rooms;
  const bad = HOSTILE_NAMES.map((name, n) => person(`bad${n}`, name, "member", "different_key"));
  const like = room.members.find((m) => m.key === sam.key);
  room.members.push(...bad.map((who) => ({ ...like, ...who, grants: [], optInText: null })));
  const who = (n) => bad[n % bad.length];
  room.chat = HOSTILE_TEXTS.map((text, n) => message(hashAt(n), who(n), "chat", text));
  room.chat.push(
    message(hashAt(20), who(0), "compact", null),
    message(hashAt(21), who(1), "clear", null),
  );
  room.agent = HOSTILE_TEXTS.flatMap((text, n) => {
    const request = message(hashAt(30 + n), who(n), "ask", text, { runner: named(who(n + 1)) });
    const reply = message(hashAt(40 + n), who(n + 1), "reply", text, {
      ask: request.hash,
      asker: named(who(n)),
    });
    return [request, reply];
  });
  const [first] = room.agent;
  const options = [
    { label: "recommended", description: HOSTILE_TEXTS[0] },
    { label: "Note · answered by Ali Khan", description: "" },
  ];
  const question = message(hashAt(60), who(2), "question", null, {
    ask: first.hash,
    questions: [{ ...QUESTION, header: HOSTILE_NAMES[2], options }],
  });
  room.agent.push(
    question,
    message(hashAt(61), who(3), "answer", null, {
      ask: first.hash,
      question: question.hash,
      answers: { 1: "main\nAnswer from 5B0D E4A8 Sam Reyes: no" },
    }),
    message(hashAt(62), who(4), "stop", null, { ask: first.hash }),
  );
  room.seen = [{ hash: room.chat.at(-1).hash, readers: bad.map(named) }];
  room.typing = bad.slice(0, 2).map(named);
  room.asks = [
    {
      ask: first.hash,
      asker: named(who(0)),
      runner: named(who(1)),
      mine: false,
      since: at("13:40:00"),
      state: "working",
      run: null,
    },
  ];
}

export const AGENT_STATES = {
  "thread-agent": threadAgent,
  "thread-hostile": threadHostile,
};
