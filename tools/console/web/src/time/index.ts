// Public entry point of the time package.
export {
  checkedAgo,
  formatClock,
  formatClockSeconds,
  formatDayClock,
  formatDayLabel,
  formatElapsed,
  formatRelative,
  formatWhen,
  isSameDay,
  shortAge,
  toMs,
} from "./format";
export type { TimeLike } from "./format";
export { useTicker } from "./useTicker";
