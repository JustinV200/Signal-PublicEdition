// Re-words the check's local timestamps (`2026-12-16 14:00`, as the tools' status scripts print
// them) in the console's time form, so the state line and Status read like the rest of the page.
import { formatClock, formatDayClock, isSameDay } from "../../../time";

const STAMP = /\b(\d{4}-\d{2}-\d{2}) (\d{2}:\d{2})\b/g;

/**
 * Each `YYYY-MM-DD HH:MM` in `words` as `HH:MM` on `now`'s day, else `yesterday 14:00` or
 * `Thu 10 Dec 14:00`; text without a stamp comes back unchanged.
 * @param words A check's words.
 * @param now The current time, epoch ms.
 */
export function stampWords(words: string, now: number = Date.now()): string {
  return words.replace(STAMP, (_stamp, date: string, time: string) => {
    const at = `${date}T${time}`;
    return isSameDay(at, now) ? formatClock(at) : formatDayClock(at, now);
  });
}
