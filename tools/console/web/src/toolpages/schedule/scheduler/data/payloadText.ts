// A fired event's payload as plain text for the history (ds7 4): JSON is pretty-printed, the
// wrapper tags the mail and text tools put round untrusted words are dropped so a subject reads
// cleanly, and anything else (markup included) stays literal text. Pure; the page shows the
// result in a text node, so nothing from an event is ever HTML.

/** The only strings removed from a payload. */
export const UNTRUSTED_TAGS = [
  "<untrusted_email_content>",
  "</untrusted_email_content>",
  "<untrusted_sms_content>",
  "</untrusted_sms_content>",
] as const;

/** Shown under a payload the scheduler cut. */
export const CUT_WORDS = "(cut: only the first 4,000 characters are kept)";

const INDENT = 2;

/** `payload` pretty-printed when it is JSON, else as it is, with the wrapper tags removed. */
export function payloadText(payload: string): string {
  const bare = UNTRUSTED_TAGS.reduce((text, tag) => text.split(tag).join(""), payload);
  try {
    return JSON.stringify(JSON.parse(bare), null, INDENT);
  } catch {
    // A cut payload or usage's plain words aren't JSON: show them as sent.
    return bare;
  }
}
