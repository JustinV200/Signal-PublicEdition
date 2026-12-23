// A stored model reference in words. Labels come from the daemon; a model the list doesn't
// hold is shown as stored, or by its file name alone when it is a path. Pure.
import type { Catalog, CatalogModel } from "../../api";

const SOURCE_PREFIX = /^(local|codex)\//;
const FILE_PATH = /^(?:[/~\\]|[A-Za-z]:)/;

export const modelsOf = (catalog: Catalog | null, source: string): CatalogModel[] =>
  catalog?.sources.find((row) => row.source === source)?.models ?? [];

export function findModel(catalog: Catalog | null, ref: string): CatalogModel | undefined {
  return catalog?.sources.flatMap((row) => row.models).find((model) => model.ref === ref);
}

export function nameOf(ref: string, catalog: Catalog | null): string {
  const found = findModel(catalog, ref);
  if (found) return found.label;
  const name = ref.replace(SOURCE_PREFIX, "");
  return FILE_PATH.test(name) ? (name.split(/[\\/]/).pop() ?? name) : ref;
}
