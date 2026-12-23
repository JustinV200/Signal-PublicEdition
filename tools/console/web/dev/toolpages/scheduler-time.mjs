// Time helpers for the Scheduler mock's canned data: ISO times relative to now.
const pad = (n) => String(n).padStart(2, "0");

/** ISO with the local offset, `days` from today at `h:m`. */
export function at(days, h, m = 0) {
  const d = new Date();
  d.setDate(d.getDate() + days);
  d.setHours(h, m, 0, 0);
  const off = -d.getTimezoneOffset();
  const sign = off < 0 ? "-" : "+";
  const zone = `${sign}${pad(Math.floor(Math.abs(off) / 60))}:${pad(Math.abs(off) % 60)}`;
  const day = `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
  return `${day}T${pad(d.getHours())}:${pad(d.getMinutes())}:00${zone}`;
}

/** The same moment as the daemon's local `YYYY-MM-DDTHH:MM:SS` (what `to_local_iso` returns). */
export const localIso = (iso) => iso.slice(0, 19);
