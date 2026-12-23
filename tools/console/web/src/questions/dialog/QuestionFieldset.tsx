// One asked question: its text as the legend, the options as radios (pick
// one) or checkboxes (pick any), and Other last with its own text field. All
// agent text renders as plain text; a room's also has what would hide or
// collapse spelled out (`roomText`), for drawing only (the pick and the answer use the original).
import { useId, useRef } from "react";
import type { AskedQuestion } from "../../api";
import { roomText } from "../../state";
import { Mark } from "../../ui";
import type { MarkShape } from "../../ui";
import { choose, chooseOther, MAX_ANSWER_CHARS, typeOther } from "../picks";
import type { Pick } from "../picks";
import styles from "./dialog.module.css";

interface QuestionFieldsetProps {
  asked: AskedQuestion;
  /** Its place in the ask: the key handler finds the question by it. */
  questionIndex: number;
  /** A room's question: others may have steered its words. */
  isFromRoom: boolean;
  pick: Pick;
  onChange: (next: Pick) => void;
}

/** ○/● for a pick-one, open/filled square for a pick-any. */
function markFor(isMulti: boolean, isOn: boolean): MarkShape {
  if (isMulti) return isOn ? "square" : "squareOpen";
  return isOn ? "disc" : "ring";
}

/** One question's options and Other. */
export function QuestionFieldset(props: QuestionFieldsetProps) {
  const { asked, questionIndex, isFromRoom, pick, onChange } = props;
  const draw = (text: string) => (isFromRoom ? roomText(text) : text);
  const legendId = useId();
  const otherField = useRef<HTMLInputElement>(null);
  const isMulti = asked.multiSelect;
  const role = isMulti ? "checkbox" : "radio";
  return (
    <fieldset
      role={isMulti ? "group" : "radiogroup"}
      aria-labelledby={legendId}
      className={styles.fieldset}
    >
      <legend id={legendId} className={styles.legend}>
        {draw(asked.question)}{" "}
        {/* The count says there are more under the foot; Other is one of the choices. */}
        <span className={styles.pickHint}>
          {`· ${isMulti ? "pick any" : "pick one"} of ${asked.options.length + 1}`}
        </span>
      </legend>
      <div className={styles.options}>
        {asked.options.map((option, index) => {
          const isOn = pick.chosen.includes(index);
          return (
            <button
              key={option.label}
              type="button"
              role={role}
              aria-checked={isOn}
              data-stop
              data-option={index}
              data-question={questionIndex}
              className={styles.option}
              onClick={() => onChange(choose(pick, asked, index))}
            >
              <Mark shape={markFor(isMulti, isOn)} />
              <span className={styles.label}>
                {draw(option.label)}
                {option.label === asked.recommended && (
                  <span className={styles.recommended}>Recommended</span>
                )}
              </span>
              {option.description && (
                <span className={styles.description}>{draw(option.description)}</span>
              )}
            </button>
          );
        })}
        <div className={styles.other}>
          <button
            type="button"
            role={role}
            aria-checked={pick.isOther}
            data-stop
            data-other
            data-question={questionIndex}
            className={styles.option}
            onClick={() => {
              onChange(chooseOther(pick, asked));
              otherField.current?.focus();
            }}
          >
            <Mark shape={markFor(isMulti, pick.isOther)} />
            <span className={styles.label}>Other:</span>
          </button>
          <input
            ref={otherField}
            type="text"
            data-stop
            data-question={questionIndex}
            aria-label="Other answer"
            placeholder="type an answer"
            maxLength={MAX_ANSWER_CHARS}
            value={pick.otherText}
            onChange={(event) => onChange(typeOther(pick, asked, event.target.value))}
          />
        </div>
      </div>
    </fieldset>
  );
}
