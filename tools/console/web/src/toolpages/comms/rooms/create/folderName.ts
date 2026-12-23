// The folder a room's name becomes, for the hint under the name field. A step-for-step port of
// `folder_name` in tools/rooms store/room_folders.py; the daemon makes the real folder.

// Device names Windows reserves, with or without an extension.
const RESERVED = new Set([
  "con",
  "prn",
  "aux",
  "nul",
  "conin$",
  "conout$",
  ...[..."123456789¹²³"].flatMap((n) => [`com${n}`, `lpt${n}`]),
]);
const ILLEGAL = /[<>:"/\\|?*]/g;
/** Python's categories Cc, Cf and Cs. */
const DROPPED = /[\p{Cc}\p{Cf}\p{Cs}]/gu;
const MAX_CHARS = 64;
const FALLBACK = "Room";

/** A safe folder name for `name`: never empty, at most 64 characters. */
export function folderName(name: string): string {
  const safe = name.normalize("NFC").replace(DROPPED, "").replace(ILLEGAL, "_");
  // By code point, as Python slices.
  const cut = [...safe]
    .slice(0, MAX_CHARS)
    .join("")
    .replace(/^ +| +$/g, "")
    .replace(/[. ]+$/, "");
  if (!cut) return FALLBACK;
  const dot = cut.indexOf(".");
  const stem = dot < 0 ? cut : cut.slice(0, dot);
  if (!RESERVED.has(stem.replace(/ +$/, "").toLowerCase())) return cut;
  return `${stem}_${cut.slice(stem.length)}`;
}
