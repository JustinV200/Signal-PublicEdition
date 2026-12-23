// The words the Whiteboard's settings controls use: a slider's value in plain units, and the
// labelled choices of its selects (the saved ids stay what setup stores). Pure.
import type { SelectOption } from "../../../../ui";

const SECONDS_PER_MINUTE = 60;
const MINUTES_PER_HOUR = 60;

/** `45 s`, `10 min`, `1 h`, `1 h 30 min`: seconds in the biggest sensible unit, rounded. */
export function formatDuration(seconds: number): string {
  if (seconds < SECONDS_PER_MINUTE) return `${Math.round(seconds)} s`;
  const total = Math.round(seconds / SECONDS_PER_MINUTE);
  if (total < MINUTES_PER_HOUR) return `${total} min`;
  const hours = Math.floor(total / MINUTES_PER_HOUR);
  const minutes = total % MINUTES_PER_HOUR;
  return minutes === 0 ? `${hours} h` : `${hours} h ${minutes} min`;
}

/** `10 min`. */
export const formatMinutes = (minutes: number): string => `${minutes} min`;

/** `250 ms`. */
export const formatMs = (ms: number): string => `${ms} ms`;

/** `30 of 255`: the camera's light level out of its top. */
export const formatLight = (level: number): string => `${level} of 255`;

/** Which webcam; the saved value is the camera's number. */
export const CAMERA_OPTIONS: readonly SelectOption[] = [
  { value: "0", label: "First camera" },
  { value: "1", label: "Second camera" },
  { value: "2", label: "Third camera" },
  { value: "3", label: "Fourth camera" },
];

/** How Windows opens the camera. */
export const BACKEND_OPTIONS: readonly SelectOption[] = [
  { value: "msmf", label: "Media Foundation (the usual)" },
  { value: "dshow", label: "DirectShow (older cameras)" },
  { value: "any", label: "Let Windows pick" },
];
