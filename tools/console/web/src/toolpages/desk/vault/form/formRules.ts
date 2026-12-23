// The Add and Edit login form's pure rules: the fields, the id suggested from a name, the origin
// check, the field errors and the request bodies. There is no username or password here: the
// vault's own window collects them. The bodies are built key by key so nothing extra can ride along.
import type { SelectOption } from "../../../../ui";
import type { Login } from "../parse";

export type Confirm = "always" | "never";

/** What the page collects. */
export interface LoginFields {
  name: string;
  id: string;
  origins: string[];
  confirm: Confirm;
}

export const MAX_ORIGINS = 10;
export const MAX_NAME = 100;
const MAX_ID = 64;
export const ID_PATTERN = /^[a-z0-9][a-z0-9_-]{0,63}$/;

export const POLICY_OPTIONS: SelectOption[] = [
  { value: "always", label: "Ask me each time" },
  { value: "never", label: "Fill without asking" },
];

const MEANINGS: Record<Confirm, string> = {
  always:
    "The vault shows an Allow dialog on this PC before every fill, then Windows Hello (or your passphrase).",
  never: "No Allow dialog: Windows Hello (or your passphrase) is the only check before each fill.",
};

/** What a Fills choice means, in words. */
export const policyMeaning = (confirm: Confirm): string => MEANINGS[confirm];

/** An id from a name: `Work login` -> `work-login`, with `-2`, `-3` when taken. */
export function idFromName(name: string, takenIds: readonly string[]): string {
  const slug = name
    .normalize("NFKD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, MAX_ID)
    .replace(/-+$/, "");
  const base = slug || "login";
  if (!takenIds.includes(base)) return base;
  for (let n = 2; ; n += 1) {
    const suffix = `-${n}`;
    const candidate = base.slice(0, MAX_ID - suffix.length).replace(/-+$/, "") + suffix;
    if (!takenIds.includes(candidate)) return candidate;
  }
}

export type OriginCheck = { origin: string; note: string | null } | { error: string };

/** The exact https origin for a typed address, or the words for why not. */
export function checkOrigin(text: string): OriginCheck {
  let url: URL;
  try {
    url = new URL(text.trim());
  } catch {
    return { error: "Not a web address: use https://example.com" };
  }
  if (url.protocol !== "https:") return { error: "Only https sites" };
  if (url.username || url.password) return { error: "No user info in the address" };
  if (url.hostname.startsWith("[")) return { error: "IPv6 addresses aren't supported" };
  const isCut = url.pathname !== "/" || url.search !== "" || url.hash !== "";
  return { origin: url.origin, note: isCut ? `Using ${url.origin} (the path was dropped).` : null };
}

export type FieldErrors = Partial<Record<"name" | "id" | "origins", string>>;

/** The words for each wrong field; empty when the form can go. */
export function formErrors(
  fields: LoginFields,
  takenIds: readonly string[],
  isEdit: boolean,
): FieldErrors {
  const errors: FieldErrors = {};
  const name = fields.name.trim();
  if (name.length < 1 || name.length > MAX_NAME) {
    errors.name = `Give it a name (${MAX_NAME} characters at most).`;
  }
  if (!ID_PATTERN.test(fields.id)) {
    errors.id = "Use a-z, 0-9, - or _, starting with a letter or digit (64 at most).";
  } else if (!isEdit && takenIds.includes(fields.id)) {
    errors.id = `${fields.id} is already in the vault.`;
  }
  if (fields.origins.length === 0) errors.origins = "Add at least one site.";
  else if (fields.origins.length > MAX_ORIGINS) errors.origins = `${MAX_ORIGINS} sites at most.`;
  return errors;
}

/** The add request's body: exactly these four keys. */
export function addBody(fields: LoginFields) {
  return {
    name: fields.name.trim(),
    id: fields.id,
    origins: [...fields.origins],
    confirm: fields.confirm,
  };
}

/** The edit request's body: exactly these four keys. */
export function editBody(id: string, fields: LoginFields) {
  return {
    id,
    name: fields.name.trim(),
    origins: [...fields.origins],
    confirm: fields.confirm,
  };
}

/** The form's starting fields for a stored login (its hosts as https origins). */
export function fieldsFromLogin(login: Login): LoginFields {
  return {
    name: login.name,
    id: login.id,
    origins: login.origins.map((host) => `https://${host}`),
    confirm: login.isNeverConfirm ? "never" : "always",
  };
}
