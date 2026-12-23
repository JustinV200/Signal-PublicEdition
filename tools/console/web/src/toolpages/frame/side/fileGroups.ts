// Splits settings rows by the file they live in, in the order the files first
// appear (ds3 frame spec 3.7: each file is a sub-head with its plain name; the path is its tooltip).
import type { PageSettingRow } from "../../../api";

export interface FileGroup {
  file: string;
  /** The sub-head words: the file's plain name (`fileTitle`). */
  title: string;
  rows: PageSettingRow[];
}

/**
 * A file path as a sub-head: the last segment, extension dropped, `-` and `_` as spaces,
 * first letter capital (`tools/calendar/schedule/schedule.psd1` as `Schedule`).
 */
export function fileTitle(path: string): string {
  const name = path.split(/[/\\]/).pop() ?? path;
  const words = name.replace(/\.[^.]*$/, "").replace(/[-_]/g, " ");
  return words.charAt(0).toUpperCase() + words.slice(1);
}

/** The rows grouped by `file`; one group when they all share one. */
export function fileGroups(rows: readonly PageSettingRow[]): FileGroup[] {
  const groups = new Map<string, PageSettingRow[]>();
  for (const row of rows) groups.set(row.file, [...(groups.get(row.file) ?? []), row]);
  return [...groups].map(([file, grouped]) => ({ file, title: fileTitle(file), rows: grouped }));
}
