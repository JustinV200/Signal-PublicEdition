// One source's models in the menu: its header, why the whole group is off, its rows and
// `Show N more`. A row that can't be picked is `aria-disabled`, not `disabled`, so it still
// takes focus and a screen reader reads why. The panel holds one tab stop among all the rows.
import { useEffect, useId, useRef, useState } from "react";
import type { ModelGroup, ModelOption } from "../../api";
import { Button, Mark } from "../../ui";
import styles from "./model.module.css";
import { factsOf, HOW_WORDS, SHOWN_FIRST, shownOptions, tierWords } from "./modelWords";

export interface OptionGroupProps {
  group: ModelGroup;
  /** Every row is off: the agent's model can't change, or a switch is under way. */
  isOff: boolean;
  /** The row that holds the panel's tab stop. */
  activeRef: string | null;
  onRowFocus: (ref: string) => void;
  onPick: (option: ModelOption) => void;
}

/** The group's rows, first the few, then all of them. */
export function OptionGroup({ group, isOff, activeRef, onRowFocus, onPick }: OptionGroupProps) {
  /** The first row `Show N more` added; null until it is pressed. */
  const [addedAt, setAddedAt] = useState<number | null>(null);
  const listRef = useRef<HTMLUListElement>(null);
  const lineId = useId();
  const shown = shownOptions(group.options, addedAt !== null);
  const hidden = group.options.length - shown.length;

  // `Show N more` goes away with its press, so focus moves to the first row it added.
  useEffect(() => {
    if (addedAt !== null) listRef.current?.querySelectorAll("button")[addedAt]?.focus();
  }, [addedAt]);

  const showAll = () =>
    setAddedAt(group.options.findIndex((option, i) => i >= SHOWN_FIRST && !option.isCurrent));

  return (
    <div className={styles.group}>
      <h4>
        {group.title} <span className={styles.how}>· {HOW_WORDS[group.how]}</span>
      </h4>
      {group.refused && (
        <p className={styles.line} id={lineId}>
          <Mark shape="cross" /> {group.refused}
        </p>
      )}
      {shown.length > 0 && (
        <ul ref={listRef} className={styles.options} aria-label={`${group.title} models`}>
          {shown.map((option) => {
            const off = isOff || group.refused !== null || option.refused !== null;
            const facts = factsOf(option);
            return (
              <li key={option.ref}>
                <button
                  type="button"
                  className={styles.option}
                  data-model-row
                  tabIndex={option.ref === activeRef ? 0 : -1}
                  aria-current={option.isCurrent ? "true" : undefined}
                  aria-disabled={off && !option.isCurrent ? true : undefined}
                  aria-describedby={group.refused ? lineId : undefined}
                  onFocus={() => onRowFocus(option.ref)}
                  onClick={() => !off && !option.isCurrent && onPick(option)}
                >
                  <span>
                    {option.isCurrent ? (
                      <Mark shape="check" />
                    ) : (
                      option.refused && <Mark shape="cross" />
                    )}
                  </span>
                  <span className={styles.name}>{option.label}</span>
                  <span className={styles.tier}>{tierWords(option.tier)}</span>
                  {facts && <span className={styles.facts}>{facts}</span>}
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {hidden > 0 && (
        <span className={styles.more}>
          <Button onClick={showAll}>Show {hidden} more</Button>
        </span>
      )}
    </div>
  );
}
