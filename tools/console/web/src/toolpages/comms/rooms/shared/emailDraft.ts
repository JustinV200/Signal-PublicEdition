// The email kept on this PC for email sync later, and the consent to keep it, as a form holds
// them (spec 5 item 3). Nothing is sent to it now.
import type { RoomsSettings } from "../../../../api/rooms";

export interface EmailDraft {
  address: string;
  isAgreed: boolean;
  /** The field and the box show, not the remembered one-line form. */
  isOpen: boolean;
}

const EMAIL_MAX = 254;
/** One `@`, text on both sides, no spaces. */
const ADDRESS = /^[^\s@]+@[^\s@]+$/;

/** A remembered address is agreed and closed; else an empty open form. */
export function emailDraftFrom(settings: RoomsSettings | null): EmailDraft {
  const email = settings?.email;
  return email
    ? { address: email.address, isAgreed: true, isOpen: false }
    : { address: "", isAgreed: false, isOpen: true };
}

/** A new address: consent was for the old one. */
export const withAddress = (draft: EmailDraft, address: string): EmailDraft => ({
  ...draft,
  address,
  isAgreed: false,
});

/** `Change` on a remembered address: the form opens and is consented to afresh. */
export const reopened = (draft: EmailDraft): EmailDraft => ({
  ...draft,
  isAgreed: false,
  isOpen: true,
});

/** Why the draft can't be sent yet; null when it can. */
export function emailBlock(draft: EmailDraft): string | null {
  if (draft.address.length > EMAIL_MAX || !ADDRESS.test(draft.address)) {
    return "type an email address first";
  }
  return draft.isAgreed ? null : "tick the email line first";
}
