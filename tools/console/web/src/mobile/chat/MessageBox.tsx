// The phone's message box: a label, the text, and Send. Main's chat and a room's chat draw the
// same one, so both look and size alike. It keeps nothing: all of it comes in as props.
import type { ReactNode, Ref } from "react";
import { Button } from "../../ui";
import styles from "./chat.module.css";

export interface MessageBoxProps {
  id: string;
  /** Read by screen readers; the box itself shows `placeholder`. */
  label: ReactNode;
  value: string;
  onChange: (text: string) => void;
  placeholder?: string;
  boxRef?: Ref<HTMLTextAreaElement>;
  isReadOnly?: boolean;
  send: {
    onClick: () => void;
    /** Off, with the reason as a tooltip only. */
    quietReason?: string;
    /** Off, with the reason shown. */
    disabledReason?: string;
    isPending?: boolean;
  };
  /** Between the text and Send (a hint, another button). */
  children?: ReactNode;
}

/** The label, the textarea and Send. */
export function MessageBox({
  id,
  label,
  value,
  onChange,
  placeholder,
  boxRef,
  isReadOnly,
  send,
  children,
}: MessageBoxProps) {
  return (
    <div className={styles.entry}>
      <label className={styles.hidden} htmlFor={id}>
        {label}
      </label>
      <textarea
        id={id}
        ref={boxRef}
        className={styles.box}
        value={value}
        readOnly={isReadOnly}
        onChange={(event) => onChange(event.target.value)}
        placeholder={placeholder}
        rows={2}
      />
      {children}
      <Button
        primary
        onClick={send.onClick}
        quietReason={send.quietReason}
        disabledReason={send.disabledReason}
        pending={send.isPending}
        awaitsInput
      >
        Send
      </Button>
    </div>
  );
}
