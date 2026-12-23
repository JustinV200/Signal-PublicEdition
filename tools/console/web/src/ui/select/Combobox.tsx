// The Select's typeahead for long lists (an ARIA 1.2 combobox with a listbox popup): the
// input shows the chosen label; typing opens the list and filters it; the arrow keys move
// the active option, Enter picks it, Escape and Tab close without picking. It calls
// `onChange` only when the owner picks. The active option shows a `›` marker and an
// outline and the chosen one a `✓`, so neither rests on colour alone.
import { useEffect, useId, useState } from "react";
import { groupOptions, matchOptions, moveActive } from "./options";
import type { SelectOption } from "./options";
import styles from "./select.module.css";

interface ComboboxProps {
  id: string;
  /** Every option, the current value included (see `withCurrent`). */
  options: readonly SelectOption[];
  value: string;
  onChange: (value: string) => void;
  disabledReason?: string;
  className: string;
  "aria-label"?: string;
  "aria-describedby"?: string;
  "aria-invalid"?: boolean;
}

/** The typeahead picker. */
export function Combobox({
  id,
  options,
  value,
  onChange,
  disabledReason,
  className,
  "aria-label": ariaLabel,
  "aria-describedby": describedBy,
  "aria-invalid": invalid,
}: ComboboxProps) {
  const listId = useId();
  const [isOpen, setIsOpen] = useState(false);
  // What the owner has typed since opening; null shows the chosen label.
  const [query, setQuery] = useState<string | null>(null);
  const [active, setActive] = useState(-1);
  const chosen = options.find((option) => option.value === value);
  const groups = groupOptions(matchOptions(options, query ?? ""));
  // The rows in the order they are drawn, so the active index matches what is on screen.
  const rows = groups.flatMap((group) => group.options);
  const rowId = (index: number) => `${listId}-row-${index}`;
  const activeId = isOpen && active >= 0 ? rowId(active) : undefined;

  useEffect(() => {
    if (activeId) document.getElementById(activeId)?.scrollIntoView({ block: "nearest" });
  }, [activeId]);

  const open = (startAt: number) => {
    setIsOpen(true);
    setActive(startAt);
  };
  const close = () => {
    setIsOpen(false);
    setQuery(null);
  };
  const pick = (option: SelectOption) => {
    close();
    if (option.value !== value) onChange(option.value);
  };
  const onKeyDown = (event: React.KeyboardEvent) => {
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const step = event.key === "ArrowDown" ? 1 : -1;
      if (!isOpen)
        return open(
          Math.max(
            0,
            rows.findIndex((r) => r.value === value),
          ),
        );
      setActive(moveActive(active, step, rows.length));
    } else if (event.key === "Enter" && isOpen) {
      event.preventDefault(); // a form's Enter must not submit while a list is open
      const option = rows[active];
      if (option) pick(option);
    } else if (event.key === "Escape" && isOpen) {
      event.preventDefault();
      close();
    }
  };

  return (
    <span className={styles.combo}>
      <input
        id={id}
        className={className}
        type="text"
        role="combobox"
        autoComplete="off"
        spellCheck={false}
        aria-expanded={isOpen}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={activeId}
        aria-label={ariaLabel}
        aria-describedby={describedBy}
        aria-invalid={invalid}
        disabled={Boolean(disabledReason)}
        title={disabledReason ?? ariaLabel}
        value={isOpen && query !== null ? query : (chosen?.label ?? "")}
        onChange={(event) => {
          setQuery(event.target.value);
          open(0);
        }}
        onFocus={(event) => event.target.select()}
        onKeyDown={onKeyDown}
        onBlur={close}
      />
      {isOpen && (
        <ul id={listId} role="listbox" className={styles.list}>
          {rows.length === 0 && (
            <li role="presentation" className={styles.none}>
              No match for &quot;{query}&quot;
            </li>
          )}
          {groups.map(({ group, options: members }, groupIndex) => (
            <li key={group} role="presentation">
              {group !== "" && (
                <span id={`${listId}-g-${groupIndex}`} className={`hud-label ${styles.heading}`}>
                  {group}
                </span>
              )}
              <ul
                role="group"
                aria-labelledby={group !== "" ? `${listId}-g-${groupIndex}` : undefined}
              >
                {members.map((option) => {
                  const index = rows.indexOf(option);
                  return (
                    <li
                      key={option.value}
                      id={rowId(index)}
                      role="option"
                      aria-selected={option.value === value}
                      data-active={index === active || undefined}
                      className={styles.row}
                      onMouseDown={(event) => event.preventDefault()}
                      onClick={() => pick(option)}
                    >
                      {option.label}
                    </li>
                  );
                })}
              </ul>
            </li>
          ))}
        </ul>
      )}
    </span>
  );
}
