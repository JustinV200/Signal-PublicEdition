// Where Signal is on this PC, for the Copy contexts under it. The server's `console open` line
// (store `openCommand`) is the one place the page hears it; the phone never does, so it is null there.
import { createContext } from "react";

/** Signal's folder, or null when the page doesn't know it. */
export const SignalFolder = createContext<string | null>(null);

/** The folder in `uv run --project "<folder>/tools/console" ... console open`; null without one. */
export function folderOf(openCommand: string | null): string | null {
  return /--project "([^"]+)[\\/]tools[\\/]console"/.exec(openCommand ?? "")?.[1] ?? null;
}
