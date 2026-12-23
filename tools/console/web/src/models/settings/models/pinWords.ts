// The words for an abliterated model's file, state by state.
import type { PinState } from "../../../api";

export const NOT_PINNED =
  "Not pinned, so it can't run. Pinning checks its file and shows you who made it.";
export const CHANGED =
  "Can't run: its file changed since you pinned it. If you changed it, pin it again.";
export const MEANS =
  "Yes means you trust this uploader's file. Signal runs only this exact file: if it changes, you're asked again. The original model's licence still applies.";

const clockTime = (epochSeconds: number) =>
  new Date(epochSeconds * 1000).toLocaleTimeString("en-US", {
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });

export function checkingWords(since: number | null): string {
  const at = since === null ? "" : `, since ${clockTime(since)}`;
  return `Checking the file${at}. This can take from half a minute to several minutes. You can leave this page.`;
}

export function pinnedWords(pin: PinState, normalName: string | null): string {
  const pair = normalName
    ? `Its normal version is ${normalName}.`
    : "It has no normal version on this PC, so pick it by name.";
  return `Pinned ${pin.pinnedOn}. ${pair}`;
}
