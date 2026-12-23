// The skills routes (console c02a, c02b, c05), typed. Reads and simple writes go
// through `request`; the ones whose 409 carries more than words (import's `clash`,
// approve's fresh `review`) go through `postRefusable`.
import { request } from "../client";
import { isDict, stringOr } from "../parseFields";
import { parseCatalog, parsePending, parseReview } from "./parse";
import { postRefusable } from "./refusable";
import type {
  ApproveResult,
  CatalogSkill,
  Clash,
  ImportRequest,
  ImportResult,
  PendingImport,
  ReviewResult,
} from "./types";

/** GET /api/skills: every skill Signal can see (repo, yours, plugins). */
export async function getSkills(): Promise<CatalogSkill[]> {
  return parseCatalog(await request("/api/skills"));
}

/** GET /api/skills/pending: imports waiting for approval. */
export async function getPending(): Promise<PendingImport[]> {
  return parsePending(await request("/api/skills/pending"));
}

function parseClash(raw: unknown): Clash | null {
  if (!isDict(raw)) return null;
  const name = stringOr(raw.name, "");
  return name ? { name, canReplace: raw.canReplace === true } : null;
}

/** POST /api/skills/import: quarantine a folder or git skill. A taken name comes back as a `clash`. */
export async function importSkill(body: ImportRequest): Promise<ImportResult> {
  const reply = await postRefusable("/api/skills/import", body);
  if (reply.ok) {
    const name = isDict(reply.body) ? stringOr(reply.body.name, "") : "";
    return { kind: "imported", name };
  }
  const clash = parseClash(reply.body.clash);
  return clash
    ? { kind: "clash", reason: reply.reason, clash }
    : { kind: "refused", reason: reply.reason };
}

/** POST /api/skills/review: the whole waiting import, file by file. */
export async function openReview(name: string): Promise<ReviewResult> {
  const reply = await postRefusable("/api/skills/review", { name });
  if (!reply.ok) return { kind: "refused", reason: reply.reason };
  const review = parseReview(reply.body);
  if (!review) throw new Error("/api/skills/review: unexpected reply");
  return { kind: "review", review };
}

const NOT_INSTALLED_WORDS = "Not installed.";

/**
 * POST /api/skills/approve: install the import whose snapshot is `digest`. The reply
 * stays open while the desktop dialog is up. Sends exactly `{name, digest}`.
 */
export async function approveSkill(name: string, digest: string): Promise<ApproveResult> {
  const reply = await postRefusable("/api/skills/approve", { name, digest });
  if (!reply.ok) {
    const review = parseReview(reply.body.review);
    return review ? { kind: "changed", review } : { kind: "refused", reason: reply.reason };
  }
  const body = isDict(reply.body) ? reply.body : {};
  if (body.installed === true) return { kind: "installed", name: stringOr(body.name, name) };
  return { kind: "notInstalled", reason: stringOr(body.reason, NOT_INSTALLED_WORDS) };
}

/** POST /api/skills/discard: remove a waiting import. */
export async function discardImport(name: string): Promise<boolean> {
  const reply = await request("/api/skills/discard", { name });
  return isDict(reply) && reply.removed === true;
}

/** POST /api/skills/make: start a Make one with Claude run (202; the outcome is a feed note). */
export async function makeSkill(idea: string): Promise<void> {
  await request("/api/skills/make", { idea });
}

/** POST /api/skills/make/stop: remove the scratch manager of a Make run. */
export async function stopMaking(agent: string): Promise<void> {
  await request("/api/skills/make/stop", { agent });
}
