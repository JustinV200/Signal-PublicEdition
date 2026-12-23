// The Relays form: a mode and the addresses as typed, one per line. The daemon's rules
// (relays/config.py): public takes none, the other modes 1 to 8 https addresses. Pure.
import type { RoomsSettings } from "../../../../../api/rooms";

export type RelayMode = RoomsSettings["relays"]["mode"];

export interface RelayForm {
  mode: RelayMode;
  text: string;
}

/** Which relays this PC uses, in a few words. The daemon uses both lists together, so the
 * middle one is not a backup. */
export const RELAY_MODE_WORDS: Record<RelayMode, string> = {
  public: "iroh public relays",
  public_then_custom: "iroh public relays and yours",
  // Not "only": iroh still looks addresses up with its makers and dials relays it learns there.
  custom: "your relays, not iroh's public list",
};

const MAX_URLS = 8;
const MAX_URL_CHARS = 256;

export const relayForm = (relays: RoomsSettings["relays"]): RelayForm => ({
  mode: relays.mode,
  text: relays.urls.join("\n"),
});

export const sameForm = (a: RelayForm, b: RelayForm): boolean =>
  a.mode === b.mode && a.text === b.text;

const urlsOf = (text: string): string[] =>
  text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);

/** The first thing wrong, naming the line as typed; null when it can be saved. */
export function relayProblem({ mode, text }: RelayForm): string | null {
  if (mode === "public") return null;
  for (const [index, line] of text.split("\n").entries()) {
    const url = line.trim();
    if (url && !url.startsWith("https://")) return `line ${index + 1} must start with https://`;
    if (url.length > MAX_URL_CHARS) return `line ${index + 1} is over ${MAX_URL_CHARS} characters`;
  }
  const count = urlsOf(text).length;
  if (count === 0) return "list at least one relay address";
  return count > MAX_URLS ? `at most ${MAX_URLS} relay addresses` : null;
}

export const toRelays = ({ mode, text }: RelayForm): RoomsSettings["relays"] => ({
  mode,
  urls: mode === "public" ? [] : urlsOf(text),
});
