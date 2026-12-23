// The Scheduler mock's event checks (plan m2-u12 part C): not the real validators, but each kind's
// required fields, the words the scheduler gives them (keyed `trigger.<field>`), the trigger's
// plain words, how it is checked, the chain loop test and the self-feed test, so every state of
// the Event form can be seen without the daemon.
const MIN_INTERVAL_MINUTES = 5;
const DEFAULT_EVERY = 10;
const ITEM_ID = /^s-[A-Za-z0-9]{1,32}$/;
const FEEDS_ITSELF =
  "This would feed itself: the action wakes the agent this trigger watches, so each run would fire it again. Watch another agent, or pick another action.";
const WINDOW_WORDS = { five_hour: "5-hour", weekly: "weekly", either: "5-hour or weekly" };
const WHEN_WORDS = { finishes: "finishes", fails: "fails", either: "finishes or fails" };
// Kinds the scheduler hears about as they happen: they take no `every_minutes`.
const SUBSCRIBED = ["agent_finished", "agent_approval", "item_done"];
const KINDS = [
  "mail",
  "text",
  "room_message",
  "calendar",
  "github",
  "file",
  "web",
  "threshold",
  "agent_finished",
  "agent_approval",
  "usage_near_limit",
  "tool_down",
  "item_done",
];

const ROOM_ID = /^[0-9a-f]{64}$/;
const MAX_CONTAINS_CHARS = 200;
const SHORT_ID_CHARS = 8;

const blank = (value) => typeof value !== "string" || value.trim() === "";
const isNumber = (value) => typeof value === "number" && Number.isFinite(value);

/** Whether `kind` is one of the event kinds. */
export const isEventKind = (kind) => KINDS.includes(kind);

/** The per-kind errors, keyed by the trigger's own field names. */
function kindErrors(t, items) {
  const err = {};
  switch (t.kind) {
    case "mail":
      if (blank(t.account)) err.account = "Give the account's alias or address, such as personal.";
      if (blank(t.query)) err.query = "Fill this in.";
      break;
    case "text":
      if (blank(t.contact) && blank(t.words))
        err.words = "Give words to match, a contact, or both.";
      break;
    case "room_message":
      for (const [key, words] of [
        ["room", "Pick a room."],
        ["sender", "Pick a member."],
      ])
        if (key in t && !ROOM_ID.test(t[key])) err[key] = words;
      if ("mention_only" in t && typeof t.mention_only !== "boolean")
        err.mention_only = "This must be true or false.";
      if ("contains" in t) {
        const length = [...String(t.contains)].length;
        if (blank(t.contains)) err.contains = "Fill this in.";
        else if (length > MAX_CONTAINS_CHARS)
          err.contains = `Keep it under ${MAX_CONTAINS_CHARS} characters (this one has ${length}).`;
      }
      break;
    case "calendar":
      if (!Number.isInteger(t.minutes_before) || t.minutes_before < 1 || t.minutes_before > 1440)
        err.minutes_before = "Give a whole number of minutes from 1 to 1440.";
      break;
    case "github":
      if (blank(t.repo)) err.repo = "Give the repo as owner/name, such as octocat/hello-world.";
      if ("pr" in t === "branch" in t)
        err.pr = "Give either a PR number or a branch, not both or neither.";
      break;
    case "file":
      if (blank(t.path)) err.path = "Fill this in.";
      break;
    case "web":
      if (blank(t.url) || !t.url.startsWith("https://"))
        err.url = "Only https:// pages can be watched.";
      break;
    case "threshold":
      if (blank(t.command)) err.command = "Pick one of the allowed commands.";
      if (blank(t.field)) err.field = "Fill this in.";
      if (!isNumber(t.above ?? t.below))
        err[t.below === undefined ? "above" : "below"] = "Give a number.";
      break;
    case "item_done":
      if (typeof t.item !== "string" || !ITEM_ID.test(t.item))
        err.item = "Pick the schedule to follow.";
      else if (items && !items.some((item) => item.id === t.item))
        err.item = "The schedule it follows isn't saved any more. Pick another one.";
      break;
    default:
  }
  return err;
}

/** Field errors for an event trigger, keyed `trigger.<field>`. A preview passes no `items` (nothing stored to check against). */
export function eventErrors(t, items) {
  const err = kindErrors(t, items);
  if (!SUBSCRIBED.includes(t.kind) && "every_minutes" in t) {
    if (!Number.isInteger(t.every_minutes) || t.every_minutes < MIN_INTERVAL_MINUTES)
      err.every_minutes = `Use at least ${MIN_INTERVAL_MINUTES} minutes.`;
  }
  return Object.fromEntries(Object.entries(err).map(([key, words]) => [`trigger.${key}`, words]));
}

/** The trigger in words, the way the scheduler's `describe()` says it. */
export function describeEvent(t, items = []) {
  const q = (text) => JSON.stringify(text);
  switch (t.kind) {
    case "mail":
      return `New mail in ${t.account} matching ${q(t.query)}`;
    case "text":
      return ["A text", t.contact && `from ${q(t.contact)}`, t.words && `matching ${q(t.words)}`]
        .filter(Boolean)
        .join(" ");
    case "room_message":
      return [
        "A room message",
        t.room && `in room ${t.room.slice(0, SHORT_ID_CHARS)}`,
        t.sender && `from member ${t.sender.slice(0, SHORT_ID_CHARS)}`,
        t.mention_only && "that mentions you",
        t.contains && `containing ${q(t.contains)}`,
      ]
        .filter(Boolean)
        .join(" ");
    case "calendar":
      return `A calendar event${t.title_has ? ` with ${q(t.title_has)} in its title` : ""} ${t.minutes_before} minutes away`;
    case "github":
      return `${"pr" in t ? `PR #${t.pr}` : `CI on ${t.branch}`} in ${t.repo} changes state`;
    case "file":
      return `The file ${q(t.path)} appears or changes`;
    case "web":
      return `The page ${q(t.url)} changes`;
    case "threshold": {
      const side = t.below === undefined ? "above" : "below";
      return `${t.field} from ${t.command} goes ${side} ${t[side]}`;
    }
    case "usage_near_limit":
      return `When ${WINDOW_WORDS[t.window] ?? t.window} usage reaches ${t.at_pct ? `${t.at_pct}%` : "its limit"}`;
    case "tool_down":
      return t.tool === "any" ? "When any tool goes down" : `When the ${t.tool} tool goes down`;
    case "item_done": {
      // A followed schedule with a name is worded by it; an unnamed one by its id.
      const name = items.find((i) => i.id === t.item)?.name;
      return `When ${name ? `"${name}"` : `schedule ${t.item}`} ${WHEN_WORDS[t.when ?? "finishes"]}`;
    }
    default:
      return `When ${t.agent === "any_manager" ? "any manager" : t.agent} ${t.kind === "agent_finished" ? "finishes" : "needs approval"}`;
  }
}

/** How the trigger is checked, as the preview's `checked`. */
export const checkedOf = (t) =>
  SUBSCRIBED.includes(t.kind)
    ? { method: "subscribe" }
    : { method: "poll", minutes: t.every_minutes ?? DEFAULT_EVERY };

const nameOf = (item) => item.name || item.trigger_words || item.id;

/** The words refusing a chain that would loop back to `itemId` (edit only), else null. */
export function loopWords(itemId, trigger, items) {
  if (trigger.kind !== "item_done" || !itemId) return null;
  const byId = new Map(items.map((item) => [item.id, item]));
  const path = [itemId, trigger.item];
  for (
    let cur = byId.get(trigger.item);
    cur && path.length < 20;
    cur = byId.get(cur.trigger.item)
  ) {
    if (cur.trigger.kind !== "item_done") return null;
    path.push(cur.trigger.item);
    if (cur.trigger.item === itemId)
      return `This chain would loop back to itself (${path.map((id) => nameOf(byId.get(id) ?? { id })).join(" → ")}).`;
  }
  return null;
}

/** The words refusing an agent trigger whose action wakes the agent it watches, else null. */
export function feedsItselfWords(trigger, action) {
  if (!["agent_finished", "agent_approval"].includes(trigger.kind)) return null;
  const wakesMain =
    ["prompt_main", "run_skill"].includes(action.kind) ||
    (action.kind === "notify" && action.hand_to_main === true);
  const loops =
    (trigger.agent === "main" && wakesMain) ||
    (trigger.agent === "any_manager" && action.kind === "start_manager");
  return loops ? FEEDS_ITSELF : null;
}

/** Field errors for a notify action, keyed `action.<field>`. */
export function notifyErrors(action) {
  const err = {};
  if (!Array.isArray(action.channels) || action.channels.length === 0)
    err["action.channels"] = "Pick one or more of: phone, voice, brief.";
  if (blank(action.text)) err["action.text"] = "Fill this in.";
  return err;
}
