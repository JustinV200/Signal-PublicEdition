// Makes text from outside safe to put into a Copy context: what looks like a password, key or
// token is left out, hidden characters are spelled out, and long text is cut. A safety net for
// error texts, not a promise: a context never puts a secret in on purpose.
import { visiblePath, visibleText } from "../ui";

const LEFT_OUT = "[left out]";
const MAX_LINE_CHARS = 300;
const MAX_LOG_CHARS = 4000;
/** Cut before the patterns run too: they get slow on very long lines. */
const MAX_READ_CHARS = 3 * MAX_LOG_CHARS;

/** Characters that draw nothing: one inside `password=` would hide it from the patterns. */
const UNSEEN = /\p{Cf}/gu;
/** After `token:` and such, words that say something about it instead of being it. */
const NOT_A_SECRET =
  /^(?:missing|required|not|invalid|wrong|empty|expired|disabled|incorrect|none|null|undefined|true|false)$/i;
/** Under a `token` label, a quoted sign or two (`Unexpected token: '<'`) is no secret either. */
const MIN_SECRET_CHARS = 4;
/** Under a `tokens` label, a number this short is a count (`max tokens: 4096`). */
const COUNT = /^\d{1,6}$/;

const NAME =
  "(?:(?<![a-z])(?:pass|pwd)|password|passwd|passphrase|passcode|secret|token|credential|" +
  "(?:api|private|access|client)[-_ ]?key)(?:s|(?=[-_])[\\w-]{0,40})?";
/** The value: in quotes, in escaped quotes, or up to a space or separator. */
const VALUE = String.raw`"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|\\"[^"\n]*"|[^\s,;&})\]]+`;
/** `api_key=x`, `"token": "x"`, `AWS_SECRET_ACCESS_KEY=x`. */
const NAMED = new RegExp(`(${NAME}\\\\?["']?\\s{0,3}[:=]\\s{0,3})(${VALUE})`, "gi");
/** `--password x`. */
const FLAG = new RegExp(`(--${NAME}[= ]{1,3})(${VALUE})`, "gi");
/** A password may hold spaces: outside quotes, the rest of its line goes. */
const PHRASE = /((?:password|passphrase|passcode)\s{0,3}:\s{0,3})(?!["'\\])([^\n]+)/gi;

/**
 * Secrets known by where they are or by their own shape. As in every pattern here, the first group
 * is what stays; the rest of the match is taken out.
 */
const SHAPED: readonly RegExp[] = [
  /-----BEGIN [^-\n]{0,40}PRIVATE KEY[^-\n]{0,20}-----[\s\S]*?(?:-----END [^-\n]{0,40}-----|$)/g,
  /((?:authorization|cookie)\\?["']?\s{0,3}[:=]\s{0,3})[^\n]+/gi,
  /\b(bearer\s{1,3})(?=[\w.~+/=-]{20}|[\w.~+/=-]{0,19}\d)[\w.~+/=-]{8,}/gi,
  /(:\/\/)[^\s/@]{1,200}(?=@)/g,
  // The console's sign-in link carries its key as `#k=`, a phone pairing link as `#pair=`.
  /([#?&](?:k|key|pair|code|auth|[\w-]{0,30}(?:sig|signature|token))=)[^\s&"'#]+/gi,
  /((?:hooks\.slack\.com\/services|discord(?:app)?\.com\/api\/webhooks)\/)[^\s"']+/g,
  /\b(?:sk|pk|rk)[-_][\w-]{16,}/g,
  /\b(?:gh[pousr]_|github_pat_|glpat-|npm_|hf_|xox[abeprs]-|xapp-|tskey-)[\w-]{8,}/g,
  /\b(?:AKIA|ASIA)[0-9A-Z]{16}\b/g,
  /\bAIza[\w-]{30,}/g,
  /\b\d{8,10}:[\w-]{30,}/g,
  /\beyJ[\w-]{8,2000}\.[\w-]+(?:\.[\w-]*)?/g,
];

/** Secrets known by their label: the first group is the label, the second the value. */
const LABELLED: readonly RegExp[] = [PHRASE, NAMED, FLAG];

/**
 * Whether the value after the label `name` is no secret: empty, an ordinary word such as
 * `missing`, or, going by the label, a sign or a count.
 */
function isOrdinary(name: string, value: string): boolean {
  const bare = value.replace(/^[\\"']+|[\\"']+$/g, "");
  // Only an unquoted value runs on into the rest of a sentence.
  const word = bare === value ? bare.split(/[\s.]/)[0] : bare;
  const label = name.toLowerCase();
  // `TOKEN_PASSWORD` names a password, so it gets neither of the token exceptions.
  const isToken = label.includes("token") && !/pass|secret|key/.test(label);
  return (
    !bare ||
    NOT_A_SECRET.test(word) ||
    (isToken && bare.length < MIN_SECRET_CHARS) ||
    (isToken && label.includes("tokens") && COUNT.test(word))
  );
}

/** Marks what `match` would take out: all of it but its first group. */
function mark(marks: Uint8Array, match: RegExpExecArray): void {
  marks.fill(1, match.index + (match[1]?.length ?? 0), match.index + match[0].length);
}

/** `text` with each run of marked characters written as one LEFT_OUT. */
function leaveOut(text: string, marks: Uint8Array): string {
  let kept = "";
  for (let at = 0; at < text.length; at++) {
    if (!marks[at]) kept += text[at];
    else if (!marks[at - 1]) kept += LEFT_OUT;
  }
  return kept;
}

/**
 * The start of `text`, without what looks like a secret. Every pattern reads the same text and
 * only marks, so none can hide from another what it would have found.
 */
function withoutSecrets(text: string): string {
  const seen = text.slice(0, MAX_READ_CHARS).replace(UNSEEN, "");
  const marks = new Uint8Array(seen.length);
  for (const pattern of SHAPED) {
    for (const match of seen.matchAll(pattern)) mark(marks, match);
  }
  for (const pattern of LABELLED) {
    // A value can hold the next label (`token: secret: x`), so the search goes on from where the
    // value starts, not where it ends. On a copy: `exec` keeps its place in the pattern.
    const search = new RegExp(pattern);
    for (let match = search.exec(seen); match; match = search.exec(seen)) {
      if (!isOrdinary(match[1], match[2])) mark(marks, match);
      search.lastIndex = match.index + match[1].length;
    }
  }
  return leaveOut(seen, marks);
}

const cut = (text: string, most: number) =>
  text.length > most ? `${text.slice(0, most)}… (cut)` : text;

/** `text` on one line, so it can't add a heading or a command of its own. */
export function oneLine(text: string): string {
  return cut(visiblePath(withoutSecrets(text).replace(/\s+/g, " ").trim()), MAX_LINE_CHARS);
}

/** One line in quotes: a name or a sentence somebody else chose. */
export function quoted(text: string): string {
  return JSON.stringify(oneLine(text));
}

/** An error or a log: its line ends stay. */
export function cleanLog(text: string): string {
  return cut(visibleText(withoutSecrets(text).trim()).shown, MAX_LOG_CHARS);
}
