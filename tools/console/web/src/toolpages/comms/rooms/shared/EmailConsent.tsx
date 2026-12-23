// The email field and its consent box, or the remembered line with Change (spec 5 item 3).
// Consent is for the address on screen: editing it unticks the box.
import { useId } from "react";
import type { ReactNode } from "react";
import { look } from "../../../../rooms";
import { Button, Mark } from "../../../../ui";
import { reopened, withAddress } from "./emailDraft";
import type { EmailDraft } from "./emailDraft";
import styles from "./shared.module.css";

export function EmailConsent(props: {
  draft: EmailDraft;
  onChange(draft: EmailDraft): void;
}): ReactNode {
  const { draft, onChange } = props;
  const id = useId();
  if (!draft.isOpen) {
    return (
      <p className={look.line}>
        <span>Email: {draft.address} ·</span>
        <span>
          <Mark shape="check" /> agreed to keep it for later ·
        </span>
        <Button onClick={() => onChange(reopened(draft))}>Change</Button>
      </p>
    );
  }
  return (
    <div className={look.field}>
      <label htmlFor={id}>Email</label>
      <input
        id={id}
        className={styles.email}
        type="email"
        autoComplete="email"
        value={draft.address}
        onChange={(event) => onChange(withAddress(draft, event.target.value))}
      />
      <label className={look.check}>
        <input
          type="checkbox"
          checked={draft.isAgreed}
          onChange={(event) => onChange({ ...draft, isAgreed: event.target.checked })}
        />
        Keep this address on this PC for email sync later. Nothing is sent to it now, and members
        don&apos;t see it. It isn&apos;t your identity and isn&apos;t checked.
      </label>
    </div>
  );
}
