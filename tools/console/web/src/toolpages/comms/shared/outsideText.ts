// Text someone else wrote (an invite's title, a contact or group name) inside a chat-box starter:
// quoted with its quotes, line breaks and hidden characters escaped (state's quoteName, the same
// quoting save names get), sealed (state's sealPrompt, so an `@path` in it can't attach a file),
// then labelled `(outside text)`, the brief page's word for it, so neither the owner nor Main
// takes it for the owner's own words.
import { quoteName, sealPrompt } from "../../../state";

/** `"Advising: spring plan" (outside text)`. */
export function quoteOutside(text: string): string {
  return `${sealPrompt(quoteName(text))} (outside text)`;
}
