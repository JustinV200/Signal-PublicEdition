// The Vault action routes for the mock (plan vault-logins V3): POST /api/tools/vault/add, edit,
// password and remove. In memory only: the mock never runs the vault, opens no window and holds
// no secret. It mirrors the console's checks (a body with a secret-looking key is a 400) and its
// reply words, so the page can be looked at in every state.
//   --desk-vault-dialog saved|cancelled|timed-out|denied|locked|busy   how the "vault window"
//        ends (default saved). busy answers at once; the rest answer after 1500 ms.
//   --desk-vault-ms <ms>   how long the window stays open (default 1500; raise it to look at the
//        waiting words)
const DEFAULT_MS = 1500;
const SECRET_KEYS = /pass|pwd|secret|user|login|token|otp|pin|key|cred/i;
const NEVER_SENT =
  "the page never sends a username or password: type them in the vault's own window on this PC";
const ID = /^[a-z0-9][a-z0-9_-]{0,63}$/;
const FIELDS = {
  add: ["name", "id", "origins", "confirm"],
  edit: ["name", "id", "origins", "confirm"],
  password: ["id"],
  remove: ["id"],
};
const SUCCESS = { add: "added", edit: "edited", password: "password_changed", remove: "removed" };
const FLAGS = {
  cancelled: "cancelled",
  "timed-out": "timed_out",
  denied: "denied",
  locked: "locked",
  busy: "busy",
};
const NOUN = { add: "added", edit: "edited", password: "password changed", remove: "removed" };
const SHORT = {
  denied: "you denied it",
  cancelled: "window cancelled",
  timed_out: "window timed out",
  locked: "didn't unlock",
  exists: "id taken",
};

const isName = (v) => typeof v === "string" && v.trim().length >= 1 && v.trim().length <= 100;

const words = (reason, id, name) =>
  ({
    added: `Added ${name || id}`,
    password_changed: `Changed the password for ${name || id}`,
    edited: `Saved ${name || id}`,
    removed: `Removed ${name || id}`,
    cancelled: "Nothing saved: the vault window was cancelled",
    timed_out: "Nothing saved: the vault window closed itself after 3 minutes",
    denied: "Nothing changed: you denied it in the vault's dialog",
    locked:
      "Nothing saved: the vault didn't unlock (Windows Hello or the passphrase was cancelled)",
    exists: `${id} is already in the vault: pick another id`,
    not_found: `${id} isn't in the vault any more`,
    unchanged: "Nothing to save: no field changed",
    busy: "A vault window is already open on this PC: finish or cancel it first",
  })[reason];

/** The words for a body the console would refuse with a 400, or null when it is fine. */
function badBody(verb, body) {
  const keys = Object.keys(body);
  if (keys.some((key) => SECRET_KEYS.test(key))) return NEVER_SENT;
  const wanted = FIELDS[verb];
  for (const key of keys) if (!wanted.includes(key)) return `unknown field ${key}`;
  for (const key of wanted) if (!(key in body)) return `${key} is missing`;
  if (!ID.test(String(body.id)))
    return "id must be 1-64 of a-z, 0-9, _ or -, starting with a letter or digit";
  if ("name" in body && !isName(body.name))
    return "name must be 1-100 characters with no control characters";
  if ("confirm" in body && !["always", "never"].includes(body.confirm))
    return "confirm must be always or never";
  if ("origins" in body) {
    const list = body.origins;
    const isOk =
      Array.isArray(list) &&
      list.length >= 1 &&
      list.length <= 10 &&
      list.every((o) => /^https:\/\/[^/?#@\s]+$/.test(o));
    if (!isOk) return "add 1 to 10 site origins";
  }
  return null;
}

const hostOf = (origin) => new URL(origin).hostname;

/** Applies a successful action to the mock's logins. Returns the stored name. */
function apply(verb, body, logins) {
  const at = logins.findIndex((l) => l.id === body.id);
  if (verb === "remove") return logins.splice(at, 1)[0].name;
  if (verb === "password") return logins[at].name;
  const fields = {
    name: body.name.trim(),
    origins: body.origins.map(hostOf),
    confirm: body.confirm,
  };
  if (verb === "edit") Object.assign(logins[at], fields);
  else logins.push({ id: body.id, ...fields, last_fill: null });
  return fields.name;
}

/** What the vault would answer when the window ends normally, before the flag changes it. */
function reasonFor(verb, body, logins) {
  const found = logins.find((l) => l.id === body.id);
  if (verb === "add") return found ? "exists" : null;
  if (!found) return "not_found";
  if (verb !== "edit") return null;
  const same =
    found.name === body.name.trim() &&
    found.confirm === body.confirm &&
    found.origins.join() === body.origins.map(hostOf).join();
  return same ? "unchanged" : null;
}

/** The activity row the provider would make from the audit line. */
function activityRow(verb, reason, id, name) {
  if (reason === SUCCESS[verb]) {
    const text = {
      add: `added ${name}`,
      edit: `${name} edited`,
      password: `${name} → password changed`,
      remove: `removed ${id}`,
    }[verb];
    return [NOUN[verb], text];
  }
  const short = SHORT[reason] ?? reason.replace("_", " ");
  const label = name || id;
  const text = {
    add: `${label}: not added`,
    edit: `${label}: not edited`,
    password: `${label}: password not changed`,
    remove: `${label}: not removed`,
  }[verb];
  return ["cancelled", `${text} (${short})`];
}

/** `(verb, body, res, json) => boolean`: answers a vault action route, true when it did. */
export function makeVaultActions(args, logins, record) {
  const flag = String(args["desk-vault-dialog"] ?? "saved");
  const delay = Number(args["desk-vault-ms"]) || DEFAULT_MS;
  return (verb, body, res, json) => {
    if (!(verb in FIELDS)) return false;
    const refusal = badBody(verb, body);
    if (refusal) return (json(res, 400, { error: refusal }), true);
    const early = reasonFor(verb, body, logins);
    const reason = flag === "busy" ? "busy" : (early ?? FLAGS[flag] ?? SUCCESS[verb]);
    const reply = () => {
      const stored = logins.find((l) => l.id === body.id)?.name ?? "";
      const ok = reason === SUCCESS[verb];
      const name = ok ? apply(verb, body, logins) : (body.name ?? stored);
      if (reason !== "busy") record(...activityRow(verb, reason, body.id, name));
      json(res, 200, { ok, reason, words: words(reason, body.id, name), id: body.id, name });
    };
    // The vault answers busy, exists, not_found and unchanged before it opens a window.
    if (early || reason === "busy") reply();
    else setTimeout(reply, delay);
    return true;
  };
}
