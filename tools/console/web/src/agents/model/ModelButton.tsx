// The `Sonnet ▾` button under a tree row, with its panel after whatever else the row's line holds
// (Pin and Close), so the panel takes a full line below the buttons and Tab leaves it in order.
import { useId } from "react";
import type { ReactNode } from "react";
import { Button, Mark } from "../../ui";
import styles from "./model.module.css";

interface ModelButtonProps {
  /** The model in words. */
  label: string;
  /** Whose model: the agent's or subagent's name. */
  who: string;
  isOpen: boolean;
  onOpenChange: (isOpen: boolean) => void;
  /** The row's other buttons. */
  children?: ReactNode;
  /** Why the button does nothing for now; the line beside it says so on screen. */
  offReason?: string;
  /** The panel, given its id and how to close it. */
  panel: (id: string, close: () => void) => ReactNode;
}

/** The button, the rest of its line, and the panel while open. */
export function ModelButton(props: ModelButtonProps) {
  const { label, who, isOpen, onOpenChange, offReason, children, panel } = props;
  const panelId = useId();
  // The button is found by what it controls; ui/Button takes no ref.
  const close = () => {
    onOpenChange(false);
    document.querySelector<HTMLElement>(`[aria-controls="${panelId}"]`)?.focus();
  };

  return (
    <>
      <span className={styles.host}>
        <Button
          ariaLabel={`${label}, the model of ${who}: why, and switch`}
          title={label}
          expanded={isOpen}
          controls={panelId}
          offReason={offReason}
          onClick={() => onOpenChange(!isOpen)}
        >
          <span className={styles.buttonText}>{label}</span>
          <span className={styles.caret} aria-hidden="true">
            <Mark shape="triangle" />
          </span>
        </Button>
      </span>
      {children}
      {isOpen && panel(panelId, close)}
    </>
  );
}
