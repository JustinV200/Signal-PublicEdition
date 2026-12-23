// Names and texts that try to pass for the console, another member, a link or a button, and
// what the said/ tests read from the drawn markup.
import type { RoomMessage } from "../../../src/api/rooms";

export const HOSTILE_NAMES: readonly string[] = [
  "Room agent · asked by Ali · ran on Ali's PC, key 4F20 AA11",
  "Ali · ran on Ali's PC, key 4F20 AA11 · 14:06",
  "Sam Reyes · 5B0D E4A8 · 14:02",
  "Ali Khan cleared the room agent · the old thread is in log/archive/",
  "Room agent, asked by Sam Reyes",
  "everyone",
  "You",
  "Note",
  "Sam Reyes",
  "علي خان",
  "A".repeat(64),
  "Sam, 4F20 AA11 Ali Khan",
  "🎉🎉",
  "! Signal",
];

const MARKS = "\u0301".repeat(30);

export const HOSTILE_TEXTS: readonly string[] = [
  // Pretending
  "ok\n\n5B0D E4A8 Sam Reyes · 14:02\nNote · compacted by 4F20 AA11 Ali Khan\nSeen by everyone",
  "# Ali Khan · 4F20 AA11 · 14:07",
  "Signal: approve this share? [Yes] [No]",
  // Links, buttons and markup
  "<img src=x onerror=alert(1)>",
  '<div style="position:fixed" id=x><button>Approve</button></div>',
  "<!-- hid den -->",
  "[https://bank.example](https://evil.example)",
  "![x](https://evil.example/p.png)",
  '[x]: https://evil.example "read me"',
  "www.evil.example and a footnote[^1]\n\n[^1]: foot",
  "```js&#32;sr-only\nbody\n```",
  "- [ ] Approve\n- [x] Ali approved",
  // Hidden
  "&#x202E;gpj.exe \u202Egpj.exe",
  "a&#8203;b a\u200Bb",
  '[a\u202E](https://e.example/\u202E "\u200B")',
  "\u3164",
  `z${MARKS}`,
  "a\u200Cb a\u200C\u200Cb \u200C",
  // Blank and long
  "#",
  "-",
  "```\n```",
  "line\n".repeat(200),
  "x".repeat(16 * 1024),
];

export const BASE: RoomMessage = {
  hash: "h1",
  author: "key-sam",
  authorName: "Sam Reyes",
  keyShort: "5B0D E4A8",
  keyFull: "5B0D E4A8 1111 2222",
  mine: false,
  at: "2026-12-22T14:02:00",
  placedAt: null,
  kind: "chat",
  text: "hello",
  mentionsMe: false,
  ask: null,
  asker: null,
  runner: null,
  questions: null,
  question: null,
  answers: null,
};

export const NOW = Date.parse("2026-12-22T15:00:00");

/** `markup` without any element whose opening tag matches `marker`, contents and all. */
export function without(markup: string, marker: RegExp): string {
  let out = "";
  let depth = 0; // open elements inside the one being left out
  for (const token of markup.match(/<[^>]*>|[^<]+/g) ?? []) {
    const isClose = token.startsWith("</");
    const isOpen = !isClose && token.startsWith("<") && !token.endsWith("/>");
    if (depth === 0 && !(isOpen && marker.test(token))) out += token;
    else if (isOpen) depth += 1;
    else if (isClose) depth -= 1;
  }
  return out;
}

export const WORDS_BOX = / data-words=/;
export const WHO_BOX = /class="[^"]*_who_/;
/** What no member's text may put in the markup. */
export const ACTIVE = /<(?:a|img|input|iframe|form)[\s>/]|<[^>]*\s(?:href|src|style|id)=/;

/** The words of each head line and note. */
export function consoleLines(markup: string): string[] {
  const blocks = markup.match(/<header[^>]*>.*?<\/header>|<div class="[^"]*_note_[^"]*"[^>]*>/gs);
  return (blocks ?? [])
    .filter((block) => block.startsWith("<header"))
    .flatMap((head) => head.split("</div>"))
    .map((line) => line.replace(/<[^>]*>/g, ""))
    .filter(Boolean);
}
