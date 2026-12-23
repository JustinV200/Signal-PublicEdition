// A POST that reads a 409's body. `request()` in ../client throws a 409 away as an Error
// with only its words; the skills routes put a name `clash` or a whole fresh `review` in
// it, which the page needs. Everything else (401, other failures) behaves as `request()`.
import { errorMessage, fetchOrExplain, rejectUnauthorized } from "../client";
import { isDict, stringOr } from "../parseFields";
import type { Dict } from "../parseFields";
import { authHeaders } from "../token";

const HTTP_CONFLICT = 409;
/** The words when a 409 carries no `error`. */
const REFUSED_WORDS = "refused";

export type Refusable = { ok: true; body: unknown } | { ok: false; body: Dict; reason: string };

/** POSTs JSON; a 409 comes back as `{ok: false}` with its body, any other failure throws. */
export async function postRefusable(path: string, body: unknown): Promise<Refusable> {
  const response = await fetchOrExplain(path, {
    method: "POST",
    credentials: "same-origin",
    headers: { ...authHeaders(), "content-type": "application/json" },
    body: JSON.stringify(body),
  });
  rejectUnauthorized(response);
  if (response.status === HTTP_CONFLICT) {
    const refusal: unknown = await response.json().catch(() => ({}));
    const dict = isDict(refusal) ? refusal : {};
    return { ok: false, body: dict, reason: stringOr(dict.error, "") || REFUSED_WORDS };
  }
  if (!response.ok) throw new Error(await errorMessage(path, response));
  return { ok: true, body: await response.json() };
}
