// The question above the box when two skills answer to a typed `/name`: one
// button each, so nothing runs until the sender has said which.
import { Button } from "../../../../ui";
import styles from "../composer.module.css";
import type { CommandChoice } from "../seam";

interface WhichSkillProps {
  name: string;
  choices: CommandChoice[];
  /** Why nothing can be sent now; greys the buttons. */
  offReason?: string;
  onChoose(choice: CommandChoice): void;
}

/** `Which /<name>?` and a button per choice. */
export function WhichSkill({ name, choices, offReason, onChoose }: WhichSkillProps) {
  const words = `Which /${name}?`;
  return (
    <div role="group" aria-label={words} className={styles.choice}>
      <span role="alert">{words}</span>
      {choices.map((choice) => (
        <Button key={choice.label} offReason={offReason} onClick={() => onChoose(choice)}>
          {choice.label}
        </Button>
      ))}
    </div>
  );
}
