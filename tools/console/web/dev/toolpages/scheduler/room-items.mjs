// The Scheduler mock's room message schedules (in the shape of scheduler-items.mjs) and one run
// history, over the rooms mock's ids and people: one with every filter, one whose room and sender
// this PC doesn't know, one with a sender only. The history's markup must show as plain text.
import { ids, PEOPLE } from "../comms/rooms/data/parts.mjs";
import { at } from "../scheduler-time.mjs";

const MAIN = { kind: "agent", id: "main-0001", name: "Main" };
const EVERY_MINUTES = 10;

const roomItem = (id, name, filters, action, triggerWords) => ({
  id,
  name,
  trigger: { kind: "room_message", ...filters, every_minutes: EVERY_MINUTES },
  action,
  conditions: {},
  limits: {},
  cooldown_minutes: 0,
  owner: "owner",
  created_by: "page",
  paused: false,
  trigger_words: triggerWords,
  checked: { method: "poll", minutes: EVERY_MINUTES },
  next_run: null,
  ended: null,
  last_run: null,
});

/** The three room schedules. */
export function roomItems() {
  const gone = { room: "dead".repeat(16), sender: "beef".repeat(16) };
  return [
    roomItem(
      "s-400a0001",
      "Website project mentions",
      { room: ids.website, sender: PEOPLE.sam.key, mention_only: true, contains: "deploy" },
      { kind: "prompt_main", prompt: "Tell me what needs deploying." },
      'A room message in room 7f3a7f3a from member 5b0d5b0d that mentions you containing "deploy"',
    ),
    roomItem(
      "s-400a0002",
      "Old room",
      gone,
      { kind: "notify", channels: ["brief"], text: "Something in the old room" },
      "A room message in room deaddead from member beefbeef",
    ),
    roomItem(
      "s-400a0003",
      "Anything from Sam",
      { sender: PEOPLE.sam.key },
      { kind: "tool_command", command: "mail-digest-run" },
      "A room message from member 5b0d5b0d",
    ),
  ];
}

/** One run of `Website project mentions`, with the payload as the scheduler writes it. */
export function roomHistory() {
  const message = (text, extra = {}) => ({
    room: ids.website,
    room_name: "Website project",
    from: PEOPLE.sam.key,
    name: PEOPLE.sam.name,
    time: 1766350000,
    mentions_me: true,
    text,
    ...extra,
  });
  return {
    "s-400a0001": [
      {
        at: at(0, 9, 30),
        result: "ran",
        reason: "sent to Main",
        link: MAIN,
        trigger: "",
        event: {
          title: "New room message from Sam Reyes (5b0d5b0d)",
          payload: JSON.stringify({
            source: "room",
            left_out: 0,
            messages: [
              message("deploy <img src=x onerror=alert(1)> tonight?"),
              message("deploy notes: step one, step two", { truncated: true }),
            ],
          }),
          cut: false,
        },
      },
    ],
  };
}
