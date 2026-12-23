// The Settings > Models requests (all PC only).
import { request } from "../client";
import { parseCatalog, parseCheck, parseModelSettings } from "./parse";
import type { AddressCheck, Catalog, ModelSettings, PinAction, RankingChange } from "./types";

/** The daemon's model list; `isFresh` asks the server and the sign-in again. */
export async function getCatalog(isFresh: boolean): Promise<Catalog> {
  return parseCatalog(await request(`/api/models/catalog${isFresh ? "?fresh=1" : ""}`));
}

/** Save one setting; resolves with the settings after it. */
export async function saveChoice(field: string, value: unknown): Promise<ModelSettings> {
  const settings = parseModelSettings(await request("/api/models/choices", { field, value }));
  if (!settings) throw new Error("the server's reply had no settings");
  return settings;
}

/** Whether a model server answers at `url`; saves nothing. */
export async function checkLocal(url: string): Promise<AddressCheck> {
  return parseCheck(await request("/api/models/check-local", { url }));
}

/** Change or confirm one row of the ranking table; a 409 means the row changed. */
export async function saveRanking(change: RankingChange): Promise<void> {
  await request("/api/models/ranking", change);
}

/** Check, approve or forget an abliterated model's file; `shown` is what a yes answers. */
export async function pinModel(
  model: string,
  action: PinAction,
  shown?: { sha256: string; uploader: string },
): Promise<void> {
  await request("/api/models/pin", { model, action, ...shown });
}
