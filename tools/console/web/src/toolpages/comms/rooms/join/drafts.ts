// What was typed on the way into a room, kept while the page is elsewhere: the code, and the
// email of a summary with its agreed box. The trust and report ticks are never kept; each
// summary starts with none.
import { createHeldStore } from "../../../../rooms";
import type { EmailDraft } from "../shared";

const CODE_KEY = "code";
const codes = createHeldStore<string>();
const emails = createHeldStore<EmailDraft>();

export const useKeptCode = (): string => codes.use(CODE_KEY) ?? "";
export const keepCode = (code: string): void => codes.set(CODE_KEY, code);
export const clearCode = (): void => codes.clear(CODE_KEY);

export const keptEmail = (room: string): EmailDraft | null => emails.get(room);
export const keepEmail = (room: string, email: EmailDraft): void => emails.set(room, email);
export const clearEmail = (room: string): void => emails.clear(room);
