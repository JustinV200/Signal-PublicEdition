// The `--rooms thread-*` states that change a room's chat (U42 plan 3.2). Each changes the first
// room of a fresh state. Dev only.
import { at, hex, named, person, PEOPLE } from "../people.mjs";
import { message } from "../threads.mjs";

const LONG_COUNT = 420;
const LIVE_MS = 2000;
const DROP_PLACED_MS = 5000;

const hashAt = (base, n) => hex((base + n).toString(16));

/** A time `n` minutes after 12:00. */
const minute = (n) => at(`${12 + Math.floor(n / 60)}:${String(n % 60).padStart(2, "0")}:00`);

// Seven members: the four, then Priya and two more.
function addMembers(room) {
  const more = [PEOPLE.priya, person("8d8d", "Lee Wong"), person("6b6b", "Noor Ali")];
  const like = room.members.find((m) => m.key === PEOPLE.sam.key);
  room.members.push(...more.map((who) => ({ ...like, ...who, grants: [], optInText: null })));
}

function threadChat(state, typers) {
  const [room] = state.rooms;
  addMembers(room);
  const { you, sam, dana, jo } = PEOPLE;
  const said = [
    [sam, "I pushed the branch."],
    [sam, "Tests pass here."],
    [sam, "Can someone else run them?"],
    [you, "Running them now."],
    [dana, "می‌خواهم این را ببینم."],
    [sam, "@Ali Khan the second one is slow."],
    [sam, "About forty seconds."],
  ];
  room.chat = said.map(([who, text], n) =>
    message(hashAt(0xc100, n), who, "chat", text, {
      at: minute(n),
      mentionsMe: text.startsWith("@Ali"),
    }),
  );
  const note = (n, who, kind) => message(hashAt(0xc100, n), who, kind, null, { at: minute(n) });
  room.chat.push(note(7, sam, "compact"), note(8, dana, "clear"));
  room.chat.push(message(hashAt(0xc100, 9), jo, "chat", "Back now.", { at: minute(9) }));
  // By two, by everyone (each other member, here or further down), and by five.
  const others = room.members.filter((m) => !m.you).map(named);
  room.seen = [
    { hash: room.chat[2].hash, readers: others.slice(0, 2) },
    { hash: room.chat[3].hash, readers: others },
    { hash: room.chat[9].hash, readers: others.slice(0, 5) },
  ];
  room.unread = { ...room.unread, chat: 3 };
  room.typing = typers.map(named);
}

function threadLong(state) {
  const [room] = state.rooms;
  const who = [PEOPLE.sam, PEOPLE.dana, PEOPLE.you, PEOPLE.jo];
  room.chat = Array.from({ length: LONG_COUNT }, (_, n) =>
    message(hashAt(0x1000, n), who[Math.floor(n / 3) % who.length], "chat", `Message ${n + 1}`, {
      at: minute(n),
    }),
  );
  room.skipped = 2;
  room.unread = { ...room.unread, chat: 12 };
}

// Sam posts while the page is open; started by the first watch of the room.
function threadLive(state) {
  threadLong(state);
  state.rooms[0].liveEveryMs = LIVE_MS;
}

function threadTimes(state) {
  const [room] = state.rooms;
  const times = [minute(30), minute(20), minute(20), "9999-12-31T23:59:59.000Z", "", minute(31)];
  room.chat = times.map((time, n) =>
    message(hashAt(0xc200, n), PEOPLE.sam, "chat", `At "${time}"`, { at: time }),
  );
  const placed = [6, 7].map((n) =>
    message(hashAt(0xc200, n), PEOPLE.dana, "chat", "My clock is ahead.", {
      at: "2027-06-01T12:00:00.000Z",
      placedAt: minute(32),
    }),
  );
  room.chat.push(...placed);
  // The sender's time passes, so the daemon stops placing one of them itself.
  state.placedUntil = { message: placed[1], ms: DROP_PLACED_MS };
}

const empty = (state) => {
  Object.assign(state.rooms[0], { chat: [], agent: [], asks: [], lastClear: minute(0) });
};

export const CHAT_STATES = {
  "thread-chat": (state) => threadChat(state, [PEOPLE.sam, PEOPLE.dana]),
  "thread-typing-one": (state) => threadChat(state, [PEOPLE.sam]),
  "thread-typing-many": (state) =>
    threadChat(state, [PEOPLE.sam, PEOPLE.dana, PEOPLE.jo, PEOPLE.priya]),
  "thread-long": threadLong,
  "thread-live": threadLive,
  "thread-times": threadTimes,
  "thread-empty": empty,
};
